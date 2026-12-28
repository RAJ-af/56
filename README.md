# Oracle Always Free VPS — Auto Retry (Every 1 Hour)

Yeh chhota script har **1 ghante** GitHub Actions (free) se aapke **Oracle Hyderabad (`ap-hyderabad-1`)** account me `funkytalk-vps` (`VM.Standard.A1.Flex`, Ubuntu 24.04 ARM64, 100 GB boot volume) banane ki koshish karega.

- Pehle `2 OCPU / 12 GB` try karta hai, agar capacity na ho to `1 OCPU / 6 GB` try karta hai.
- VM ban jaane par **duplicate nahi banata** (`ALREADY EXISTS` dikhakar ruk jata hai).

---

## Step 1: Private GitHub Repo banao
1. GitHub par **naya `Private` repo** banao (jaise `oracle-vps-retry`).
   - **Public repo bilkul mat banana.**
2. Is folder ki files upload karo:
   - `launch_oci.py`
   - `.github/workflows/retry.yml`

---

## Step 2: Oracle se 6 values nikalo
1. **API Key:** Oracle Console → **Profile icon (top right) → My profile → Tokens and keys → Add API key → Generate API key pair**.
   - **Download private key (`.pem`)** save karo.
   - **Add** dabao → screen par dikhne wala snippet copy karo:
     - `user=` → **`OCI_USER_OCID`**
     - `fingerprint=` → **`OCI_FINGERPRINT`**
     - `tenancy=` → **`OCI_TENANCY_OCID`**
2. **Subnet OCID:** **Menu → Networking → Virtual cloud networks → `Funkytalk` → Subnets → `funkytalk-public-subnet`** → uska **OCID** copy karo → **`OCI_SUBNET_OCID`**.
3. **SSH Public Key:** Apni `ssh-rsa ...` wali single-line public key → **`OCI_SSH_PUBLIC_KEY`**.

---

## Step 3: GitHub Secrets me daalo
Repo ke **Settings → Secrets and variables → Actions → New repository secret** me yeh exact **6 secrets** add karo:

| Secret Name | Kya paste karna hai |
| --- | --- |
| `OCI_USER_OCID` | `ocid1.user.oc1..` |
| `OCI_FINGERPRINT` | `aa:bb:cc:...` |
| `OCI_TENANCY_OCID` | `ocid1.tenancy.oc1..` |
| `OCI_PRIVATE_KEY` | Downloaded `.pem` file ka poora text (`-----BEGIN PRIVATE KEY-----` se end tak) |
| `OCI_SUBNET_OCID` | `funkytalk-public-subnet` ka OCID |
| `OCI_SSH_PUBLIC_KEY` | `ssh-rsa AAAA...` wali poori single line |

---

## Step 4: Test & Auto-Run
1. Repo ke **Actions** tab → **`Oracle VPS Auto Retry`** → **`Run workflow`** dabao.
2. Logs me:
   - `Out of capacity ...` aaya → matlab config 100% sahi hai, ab har 1 ghante auto-try hoga.
   - `SUCCESS! Launched 'funkytalk-vps'` aaya → badhai ho! **Oracle Console** me Public IPv4 copy karo aur Actions tab me **workflow disable** kar dena (`... → Disable workflow`).

**Security:** `.pem` private key kabhi chat, Discord, ya repo code me commit mat karna — sirf GitHub Secrets me rakho.
