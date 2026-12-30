# Ansible UI

A small, open-source web dashboard for Ansible, inspired by Ansible Tower. It reads the server inventory from a Terraform state file in Amazon S3 and runs playbooks on the servers you choose.

![Dashboard](docs/screenshots/05-ui-dashboard.png)

## Features

- **Hosts:** name, live status, IP addresses, instance type, tags and most recent job for each server
- **Playbooks:** every playbook in the `playbooks/` folder and the hosts it can run on
- **Run a playbook:** choose the target hosts and start the job from the browser
- **Live log:** follow the Ansible output while the job runs, then see the result for each host
- **Job history:** which playbook ran, on which hosts, when, and whether it succeeded

## Architecture

```text
terraform apply
      |
      v
Terraform state (S3) --------+
                             |
AWS EC2 API (live status) ---+--> FastAPI backend --> Web UI (port 8000)
                             |          |
playbooks/ folder -----------+          v
                                 ansible-playbook --> web-1, web-2
```

| Information | Source |
|---|---|
| Hosts and tags | Terraform state in S3 |
| Live status and IP addresses | AWS EC2 API |
| Playbooks | `playbooks/` folder |
| Jobs and logs | `~/ansible-ui-jobs/` on the control server |

Terraform writes its state directly to the S3 bucket. The backend only reads it, and sends the browser only the ID, name, IP addresses, type and tags of each instance. Ansible builds its inventory from the same file, so new servers appear in both places after `terraform apply`.

**Built with:** FastAPI, HTML, CSS, JavaScript, boto3, Ansible, Terraform and AWS (VPC, EC2, S3, IAM).

## Project structure

```text
.
├── app/                    FastAPI backend and web UI
├── playbooks/              Ansible playbooks (nginx, node exporter)
├── inventory/              Dynamic inventory built from the Terraform state
├── infra/
│   ├── bootstrap/          S3 bucket for the Terraform state
│   ├── envs/
│   │   ├── dev/            Development environment
│   │   └── prd/            Placeholder for production
│   └── modules/
│       ├── vpc/            VPC, subnets, internet gateway, route tables
│       ├── security-groups/
│       ├── iam/            Role for the control server
│       └── ec2/
├── scripts/deploy.sh       Installs the dashboard and Ansible on the control server
├── sample/                 Sample data for a local preview
├── tests/                  Backend tests
└── docs/screenshots/
```

## File reference

### Root folder

| File | Purpose |
|---|---|
| `README.md` | This document. |
| `ansible.cfg` | Ansible settings: uses `inventory/tfstate_inventory.py` as the inventory, sets the SSH key for the web servers and reuses SSH connections between tasks. |
| `requirements.txt` | Python packages for the backend: FastAPI, Uvicorn, boto3 and PyYAML. |
| `.env.example` | Lists the main environment variables: `TFSTATE_BUCKET`, `TFSTATE_KEY`, `AWS_REGION` and `UI_PASSWORD`. |
| `LICENSE` | MIT license terms. |
| `.gitignore` | Keeps secrets, Terraform state, variable files, virtual environments and logs out of Git. |

### `app/`: backend

| File | Purpose |
|---|---|
| `__init__.py` | Empty file that makes `app` a Python package. |
| `main.py` | The FastAPI application. It checks the password, serves the web page and defines the API routes listed below. Before starting a job, it checks that the playbook exists and that every chosen host belongs to it. |
| `tfstate.py` | Reads the Terraform state from S3, or the sample file when no bucket is set. It extracts only the required fields of each EC2 instance, gets live status and IP addresses from the EC2 API, and maps the `Role` tag to an Ansible group. |
| `playbooks.py` | Lists the YAML files in `playbooks/` with their name, target hosts and task count. A file that cannot be read is listed with an error. |
| `jobs.py` | Runs `ansible-playbook` in the background, one job at a time with a 30-minute limit. It saves the details and log of each job, reads the result for each host from the Ansible recap, and marks unfinished jobs as interrupted after a restart. |

| API route | Purpose |
|---|---|
| `GET /api/hosts` | Hosts, live status and totals |
| `GET /api/playbooks` | Playbooks and the hosts each one targets |
| `GET /api/jobs` | The 50 most recent jobs |
| `GET /api/jobs/{job_id}` | Details and log of one job |
| `POST /api/jobs` | Starts a playbook on the chosen hosts |

### `app/static/`: web UI

| File | Purpose |
|---|---|
| `index.html` | Page structure: the sidebar, the Dashboard, Hosts, Playbooks and Jobs views, the job page and the host selection dialog. |
| `app.js` | Loads data from the API and draws each view. It refreshes the data every 15 seconds and the log of a running job every 1.5 seconds. |
| `style.css` | Glass-style design and the layout for desktop and mobile screens. |
| `crystal.svg` | Logo and browser tab icon. |

### `playbooks/`

Both playbooks target `role_web`, which is `web-1` and `web-2`.

| File | Purpose |
|---|---|
| `nginx.yml` | Installs nginx, publishes a page that shows the server name, then starts nginx and enables it on boot. |
| `node_exporter.yml` | Installs Prometheus node exporter, starts it and enables it on boot, then checks that metrics are available on port 9100. |

### `inventory/`

| File | Purpose |
|---|---|
| `tfstate_inventory.py` | Dynamic inventory script that Ansible runs to get its hosts. It uses `app/tfstate.py`, so Ansible and the dashboard read the same state file. Hosts are grouped by `Role` tag and reached through their private IP addresses. |

### `infra/bootstrap/`

| File | Purpose |
|---|---|
| `main.tf` | Creates the S3 bucket for the Terraform state, with versioning, public access blocked and protection against accidental deletion. It is applied once, before the main environment, because that environment stores its state in this bucket. |
| `.terraform.lock.hcl` | Records the exact AWS provider version. `infra/envs/dev/` has its own copy. |

### `infra/envs/dev/`

| File | Purpose |
|---|---|
| `backend.tf` | Terraform and provider versions, the S3 backend with state locking, and a check that stops Terraform on the wrong AWS account. |
| `main.tf` | Connects the modules: creates the network, security groups, IAM role, SSH key pairs, control server and web servers, and routes private subnet traffic through the control server. |
| `variables.tf` | Input variables: account ID, allowed IP address, instance type, web server names and SSH public key paths. It accepts only a single `/32` address for `my_ip`. |
| `dev.tfvars` | Your own values for `account_id` and `my_ip`. You create this file, and it is not committed to Git. |
| `outputs.tf` | Prints the control server's public IP, the web servers' private IPs and the allowed source address. |
| `nat.sh` | Startup script that turns the control server into a NAT instance and keeps the setting after a reboot. |
| `tests/dev.tftest.hcl` | Terraform tests for the subnet and server counts, the NAT route and the inbound restriction. |

`infra/envs/prd/` contains only `.gitkeep`, an empty file that keeps the folder in Git for a future production environment.

### `infra/modules/`

Every module has the same four files: `main.tf` defines the resources, `variables.tf` the inputs, `outputs.tf` the values other modules need, and `versions.tf` the required AWS provider version.

| Module | What `main.tf` creates |
|---|---|
| `vpc/` | The VPC, three public and three private subnets, the internet gateway, and the public and private route tables. It also removes all rules from the default security group. |
| `security-groups/` | One security group for the control server and one for the web servers, with the rules described under [Inbound rules](#inbound-rules). |
| `iam/` | The control server's IAM role, its read-only policy and the instance profile that attaches it to the server. |
| `ec2/` | One Ubuntu 24.04 server with an encrypted 8 GB disk. The same module is used for the control server and both web servers. |

### `scripts/`

| File | Purpose |
|---|---|
| `deploy.sh` | Copies the application and the web servers' SSH key to the control server, installs Python packages and Ansible, generates the dashboard password on the first run, and sets up the `ansible-ui` system service. |

### `sample/`

| File | Purpose |
|---|---|
| `sample.tfstate` | A made-up Terraform state with three servers, for the local preview and tests. |
| `sample_status.json` | A made-up status for each of those servers. |

### `tests/`

| File | Purpose |
|---|---|
| `test_app.py` | Tests hosts and totals, playbook listing, AWS failures, and that other state data never reaches the browser. |
| `test_jobs.py` | Tests running jobs, failures, the one-job limit, password protection and refused requests. |

### `docs/screenshots/`

The 14 images used in this README: `01` to `04` show AWS, `05` to `11` the dashboard and `12` to `14` command line output.

## Infrastructure

All resources run in the Mumbai region (`ap-south-1`), in a VPC with the range `10.0.0.0/16`.

| Subnets | CIDR blocks | Servers | Route to the internet |
|---|---|---|---|
| 3 public | `10.0.1.0/24`, `10.0.2.0/24`, `10.0.3.0/24` | `control-server` | Internet gateway |
| 3 private | `10.0.7.0/24`, `10.0.8.0/24`, `10.0.9.0/24` | `web-1`, `web-2` | Control server (NAT) |

All three servers run Ubuntu 24.04 on `t3.micro` instances. The web servers have no public IP address. The control server also acts as their NAT instance, which avoids the cost of a NAT gateway. When the control server is stopped, the web servers have no outbound internet access.

### Inbound rules

| Server | Ports | Allowed source |
|---|---|---|
| Control | 22, 8000 | Your IP address only |
| Control | 80, 443 | Web servers (NAT traffic) |
| Web | 22, 80, 9100 | Control server only |

Outbound internet traffic is limited to ports 80 and 443, for packages and the AWS API.

### IAM role

The control server uses an IAM role, so it stores no AWS access keys. The role can only read the Terraform state file and describe EC2 instances.

## Local preview

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/uvicorn app.main:app --port 8000
```

Open http://localhost:8000. Without `TFSTATE_BUCKET`, the dashboard shows sample data and playbooks cannot run.

## Deployment

### Prerequisites

- An AWS account and an AWS CLI profile named `ansible-ui`
- Terraform 1.11 or later
- `rsync` and an SSH client

S3 bucket names are globally unique. To deploy your own copy, replace `talha-ansible-ui-h` in `infra/bootstrap/main.tf`, `infra/envs/dev/backend.tf`, `infra/envs/dev/main.tf` and `scripts/deploy.sh`.

### 1. Check the AWS account

```bash
export AWS_PROFILE=ansible-ui
aws sts get-caller-identity
```

### 2. Create the state bucket

```bash
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap apply -var="account_id=ACCOUNT_ID"
```

The bucket is private and has versioning enabled.

### 3. Create the SSH keys

```bash
ssh-keygen -t ed25519 -f ~/.ssh/ansible-ui-control
ssh-keygen -t ed25519 -N "" -f ~/.ssh/ansible-ui-target
```

Ansible uses the second key without anyone present, so it has no passphrase.

### 4. Create the network and servers

Create `infra/envs/dev/dev.tfvars`. Run `curl https://checkip.amazonaws.com` to find your IP address.

```hcl
account_id = "ACCOUNT_ID"
my_ip      = "YOUR_IP/32"
```

```bash
terraform -chdir=infra/envs/dev init
terraform -chdir=infra/envs/dev plan -var-file=dev.tfvars
terraform -chdir=infra/envs/dev apply -var-file=dev.tfvars
```

### 5. Deploy the dashboard

```bash
scripts/deploy.sh
```

The script installs the application and Ansible on the control server, starts the dashboard as a system service and prints its address. Run it again after any change to `app/` or `playbooks/`.

## Usage

### Sign in

Open `http://CONTROL_PUBLIC_IP:8000` and sign in as `admin`. The deploy script generates the password on the control server. To view it:

```bash
ssh -i ~/.ssh/ansible-ui-control ubuntu@CONTROL_PUBLIC_IP cat ansible-ui.env
```

### Run a playbook

1. Open **Playbooks** and select **Run playbook**.
2. Choose the hosts. Only running hosts can be selected.
3. Start the job and follow its log.

One job runs at a time.

### Add a playbook

Add a `.yml` file to `playbooks/` and run `scripts/deploy.sh`. Hosts are grouped by their `Role` tag, so `hosts: role_web` targets every server tagged `Role=web`.

### Run a playbook from the terminal

On the control server:

```bash
cd ~/ansible-ui && source ~/venv/bin/activate
export TFSTATE_BUCKET=talha-ansible-ui-h
ansible role_web -m ping
ansible-playbook playbooks/nginx.yml
```

Runs started from the terminal do not appear in the job history.

### View the nginx page

The web servers are private, so use an SSH tunnel and then open http://localhost:8080:

```bash
ssh -i ~/.ssh/ansible-ui-control -L 8080:WEB_PRIVATE_IP:80 ubuntu@CONTROL_PUBLIC_IP
```

## Tests

```bash
venv/bin/pip install pytest httpx
venv/bin/python -m pytest
terraform -chdir=infra/envs/dev test
```

The Terraform tests use a mock provider, so they need no AWS account and create no resources.

## Security

- The Terraform state can contain secrets. State files, `.tfvars` files, private keys and `.env` files are excluded by `.gitignore`.
- The web page and every API route on the control server require the password. The CSS, JavaScript and logo files do not, and they contain no server data. Port 8000 accepts connections only from your IP address.
- The dashboard uses HTTP, not HTTPS. Do not reuse its password elsewhere.

## Cost

The servers are billed while they run. Stop them when they are not in use. To delete the network and servers:

```bash
terraform -chdir=infra/envs/dev destroy -var-file=dev.tfvars
```

## Screenshots

### AWS

**VPC resource map: public and private subnets, route tables and internet gateway**

![VPC resource map](docs/screenshots/01-vpc-resource-map.png)

**EC2: all three servers running**

![EC2 instances](docs/screenshots/02-ec2-running.png)

**S3: the Terraform state file**

![Terraform state in S3](docs/screenshots/03-s3-tfstate.png)

**IAM: permissions of the control server role**

![IAM role policy](docs/screenshots/04-iam-role-policy.png)

### Running a playbook

**1. Review the hosts**

![Hosts](docs/screenshots/06-ui-hosts.png)

**2. Choose a playbook**

![Playbooks](docs/screenshots/07-ui-playbooks.png)

**3. Select the target hosts**

![Host selection](docs/screenshots/08-ui-choose-hosts.png)

**4. Follow the live log**

![Live job log](docs/screenshots/09-ui-live-log.png)

**5. Check the result for each host**

![Job result](docs/screenshots/10-ui-job-result.png)

**6. Review the job history**

![Job history](docs/screenshots/11-ui-jobs.png)

### Command line output

**Terraform: plan, outputs and resources**

![Terraform output](docs/screenshots/12-terminal-terraform.png)

**Ansible: inventory from the Terraform state, and ping**

![Ansible ping](docs/screenshots/13-terminal-ansible-ping.png)

**Ansible: node exporter playbook, and the nginx page**

![Ansible playbook run](docs/screenshots/14-terminal-playbook.png)

## License

Released under the [MIT License](LICENSE).
