# Run tiberius in Mumbai, for free, with live exchange ticks

This puts the whole stack (website, API, live feed) on one always-free
server in Oracle Cloud's **Mumbai** region, close to NSE and BSE, with
automatic HTTPS. The data path is exchange → Upstox → your Mumbai server →
your browser. The market board's *Data feed* panel shows the measured
Upstox-to-server latency.

You need:
- an Oracle Cloud account (free; a card is needed for identity checks only);
- an Upstox account, for the free Analytics Token;
- about 30 minutes.

## 1. Get the free Upstox Analytics Token
Upstox Developer Apps → **Analytics** tab → **Generate Token** → copy it.
It's read-only (it can never trade), lasts a year, and covers live market
data and IPOs from any server, with no static IP needed.

## 2. Create the Mumbai server
1. Sign up at cloud.oracle.com/free and choose **India West (Mumbai)** as
   the home region. Always Free servers can only be created in your home
   region, and you can't change it later.
2. **Compute → Instances → Create instance**
   - Image: Ubuntu 24.04.
   - Shape: **Ampere A1 (VM.Standard.A1.Flex)**, 2 OCPU and 12 GB.
     That's inside the Always Free allowance. The small
     VM.Standard.E2.1.Micro also works, but builds slowly.
   - If you see *"out of host capacity"*, Mumbai's free shapes are busy.
     Try again later or pick another availability domain.
   - Add your SSH key and create it. Note the **public IP**.
3. Open ports 80 and 443:
   - **Networking → Virtual cloud networks → your VCN → Security lists →
     Default → Add ingress rules**: source `0.0.0.0/0`, TCP, ports `80,443`.
   - Oracle's Ubuntu image also blocks them in its own firewall. On the
     server, run:
     ```bash
     sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
     sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
     sudo netfilter-persistent save
     ```

## 3. Two free domain names
At duckdns.org, sign in and create two subdomains pointing to the server's
public IP, for example `tiberius-app.duckdns.org` (the website) and
`tiberius-api.duckdns.org` (the API and live feed).

## 4. Install and start
```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER && newgrp docker
git clone https://github.com/<you>/tiberius.git && cd tiberius

cp backend/backend.env.example backend/.env   # fill in: UPSTOX_ACCESS_TOKEN, AI_MODEL_KEY,
                                               # TERMINAL_BACKEND_TOKEN, TERMINAL_WS_SECRET, LLM_* (optional)
cp web/web.env.example web/.env.local          # fill in: TERMINAL_ACCESS_PASSWORD and the three secrets
                                               # (TERMINAL_BACKEND_TOKEN / TERMINAL_WS_SECRET must match the backend)
cat > .env <<'ENV'
WEB_DOMAIN=tiberius-app.duckdns.org
API_DOMAIN=tiberius-api.duckdns.org
ENV

docker compose -f compose.yaml -f deploy/mumbai/compose.mumbai.yaml up -d --build
```
This needs Docker Compose 2.24 or newer; `get.docker.com` installs a
current version.

Open `https://tiberius-app.duckdns.org` and sign in. The board's status
line should read **Upstox live exchange feed · N ms**, and index cards are
marked **Live**.

## Updating
```bash
git pull && docker compose -f compose.yaml -f deploy/mumbai/compose.mumbai.yaml up -d --build
```

## Notes
- **Why a server, not serverless:** the live feed is a WebSocket that
  stays open all day. Serverless platforms (including the backend's Vercel
  config) stop between requests. There, tiberius falls back to Yahoo
  polling: NSE real-time, BSE about 15 minutes delayed.
- **Keeping the website on Vercel:** `web/vercel.json` pins it to
  Vercel's Mumbai region (`bom1`). Point `MARKET_TERMINAL_API_BASE_URL`
  and `MARKET_TERMINAL_WS_BASE_URL` at your Mumbai server's API domain.
- **Exchange-level latency:** the exchanges' own colocation in Mumbai and
  paid direct feeds are faster still. They're built for trading firms and
  cost lakhs a year. For a research terminal, a broker feed into a Mumbai
  server is as close as free gets.
