import os
import sys
import tempfile
import time
import oci


def env_required(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if not val:
        print(f"ERROR: Missing required secret/env var: {name}")
        sys.exit(1)
    return val


def build_oci_config(key_path: str) -> dict:
    config = {
        "user": env_required("OCI_USER_OCID"),
        "fingerprint": env_required("OCI_FINGERPRINT"),
        "tenancy": env_required("OCI_TENANCY_OCID"),
        "region": os.environ.get("OCI_REGION", "ap-hyderabad-1").strip() or "ap-hyderabad-1",
        "key_file": key_path,
    }
    oci.config.validate_config(config)
    return config


def find_existing_instance(compute, compartment_id: str, display_name: str):
    active_states = {"PROVISIONING", "RUNNING", "STARTING", "STOPPING", "STOPPED"}
    instances = oci.pagination.list_call_get_all_results(
        compute.list_instances,
        compartment_id=compartment_id,
        display_name=display_name,
    ).data
    for inst in instances:
        if inst.lifecycle_state in active_states:
            return inst
    return None


def find_ubuntu_arm_image(compute, compartment_id: str, shape: str) -> oci.core.models.Image:
    images = oci.pagination.list_call_get_all_results(
        compute.list_images,
        compartment_id=compartment_id,
        operating_system="Canonical Ubuntu",
        operating_system_version="24.04",
        shape=shape,
        sort_by="TIMECREATED",
        sort_order="DESC",
    ).data
    standard = [img for img in images if "minimal" not in (img.display_name or "").lower()]
    if standard:
        return standard[0]
    if images:
        return images[0]
    raise RuntimeError(f"No Canonical Ubuntu 24.04 image found for shape {shape}")


def try_launch(
    compute,
    compartment_id: str,
    ad_name: str,
    subnet_id: str,
    image_id: str,
    ssh_public_key: str,
    display_name: str,
    ocpus: float,
    memory_gb: float,
    boot_volume_gb: int,
    shape: str = "VM.Standard.A1.Flex",
):
    details = oci.core.models.LaunchInstanceDetails(
        availability_domain=ad_name,
        compartment_id=compartment_id,
        display_name=display_name,
        shape=shape,
        shape_config=oci.core.models.LaunchInstanceShapeConfigDetails(
            ocpus=ocpus,
            memory_in_gbs=memory_gb,
        ),
        source_details=oci.core.models.InstanceSourceViaImageDetails(
            image_id=image_id,
            boot_volume_size_in_gbs=boot_volume_gb,
            boot_volume_vpus_per_gb=10,
        ),
        create_vnic_details=oci.core.models.CreateVnicDetails(
            subnet_id=subnet_id,
            assign_public_ip=True,
        ),
        metadata={"ssh_authorized_keys": ssh_public_key},
        is_pv_encryption_in_transit_enabled=True,
    )
    return compute.launch_instance(details).data


def is_capacity_error(err: oci.exceptions.ServiceError) -> bool:
    msg = (err.message or "").lower()
    code = (err.code or "").lower()
    return (
        "out of host capacity" in msg
        or "out of capacity" in msg
        or "insufficient host capacity" in msg
        or (code == "internalerror" and "capacity" in msg)
    )


def main():
    private_key_pem = env_required("OCI_PRIVATE_KEY").replace("\\n", "\n")
    subnet_id = env_required("OCI_SUBNET_OCID")
    ssh_public_key = env_required("OCI_SSH_PUBLIC_KEY")
    tenancy_id = env_required("OCI_TENANCY_OCID")
    compartment_id = os.environ.get("OCI_COMPARTMENT_OCID", "").strip() or tenancy_id
    display_name = os.environ.get("OCI_DISPLAY_NAME", "funkytalk-vps").strip() or "funkytalk-vps"
    boot_volume_gb = int(os.environ.get("OCI_BOOT_VOLUME_GB", "100").strip() or "100")
    primary_ocpus = float(os.environ.get("OCI_OCPUS", "2").strip() or "2")
    primary_memory = float(os.environ.get("OCI_MEMORY_GB", "12").strip() or "12")
    dry_run = os.environ.get("DRY_RUN", "false").strip().lower() == "true"

    key_fd, key_path = tempfile.mkstemp(prefix="oci_key_", suffix=".pem")
    try:
        os.chmod(key_path, 0o600)
        with os.fdopen(key_fd, "w", encoding="utf-8") as f:
            f.write(private_key_pem)
            if not private_key_pem.endswith("\n"):
                f.write("\n")

        config = build_oci_config(key_path)
        compute = oci.core.ComputeClient(config)
        identity = oci.identity.IdentityClient(config)

        existing = find_existing_instance(compute, compartment_id, display_name)
        if existing:
            print(
                f"ALREADY EXISTS: '{existing.display_name}' is already {existing.lifecycle_state} "
                f"(OCID: {existing.id}). Skipping launch — disable this workflow now."
            )
            return

        ads = identity.list_availability_domains(tenancy_id).data
        if not ads:
            raise RuntimeError("No availability domains found in region.")
        ad_name = ads[0].name

        shape = "VM.Standard.A1.Flex"
        image = find_ubuntu_arm_image(compute, compartment_id, shape)
        print(f"Region: {config['region']} | AD: {ad_name} | Image: {image.display_name}")

        run_num = int(os.environ.get("GITHUB_RUN_NUMBER", "0"))
        attempts = [(primary_ocpus, primary_memory)] if run_num % 2 == 0 else [(1.0, 6.0)]
        

        if dry_run:
            print(f"DRY RUN OK: Auth, AD, and image verified. Would try shapes: {attempts}")
            return

        for idx, (ocpus, mem_gb) in enumerate(attempts):
            print(f"Trying {shape}: {int(ocpus)} OCPU / {int(mem_gb)} GB RAM / {boot_volume_gb} GB disk...")
            try:
                inst = try_launch(
                    compute=compute,
                    compartment_id=compartment_id,
                    ad_name=ad_name,
                    subnet_id=subnet_id,
                    image_id=image.id,
                    ssh_public_key=ssh_public_key,
                    display_name=display_name,
                    ocpus=ocpus,
                    memory_gb=mem_gb,
                    boot_volume_gb=boot_volume_gb,
                    shape=shape,
                )
                print(
                    f"SUCCESS! Launched '{inst.display_name}' "
                    f"({int(ocpus)} OCPU / {int(mem_gb)} GB RAM) | State: {inst.lifecycle_state} | "
                    f"OCID: {inst.id}"
                )
                print("Next: Check Oracle Console for the Public IPv4 address and disable this workflow.")
                return
            except oci.exceptions.ServiceError as err:
                if is_capacity_error(err):
                    print(f"Out of capacity for {int(ocpus)} OCPU / {int(mem_gb)} GB: {err.message}")
                    if idx < len(attempts) - 1:
                        print("Waiting 60 seconds before trying fallback shape...")
                        time.sleep(60)
                    continue
                if err.status == 429 or (err.code or "").lower() == "toomanyrequests":
                    print(f"Rate limited by Oracle API ({err.code}). Will retry in 5 minutes.")
                    return
                print(f"OCI ServiceError ({err.status} {err.code}): {err.message}")
                sys.exit(1)

        print("All shapes are out of capacity right now. Will retry automatically in 5 minutes.")
    finally:
        if os.path.exists(key_path):
            os.remove(key_path)


if __name__ == "__main__":
    main()
