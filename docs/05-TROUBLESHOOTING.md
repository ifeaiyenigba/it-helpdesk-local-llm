# Troubleshooting

## Phone cannot open the site
Use the server IP, not localhost. Phone and server must be on the same Wi-Fi or VPN. Confirm Docker is running and Windows Firewall allows port 8080 on Private networks.

## Smart Fill uses offline rules, connection refused
Ticketing cannot reach Ollama. In Docker mode, confirm both containers are running with `docker compose ps` and check `/health`.

## Smart Fill uses offline rules, HTTP error
Ollama is reachable but rejected the request, commonly because the model is missing. Run:
`docker exec it-ticketing-ollama ollama pull qwen2.5:0.5b`
Then `docker exec it-ticketing-ollama ollama list` and recheck `/health`.

## Port 11434 already in use
Windows Ollama is using the host port. The Docker Ollama container must not publish host port 11434. Remove any `"11434:11434"` mapping from `docker-compose.yml`, then force-recreate.

## Empty compose file
Replace `docker-compose.yml` from the latest package. Do not edit it with nested PowerShell commands that can empty the file.

## Update did not change files
Check `VERSION` and search `docker-compose.yml` for the expected change. Same-named downloads can cause the old zip to be used. Keep one permanent install folder.
