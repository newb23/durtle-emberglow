# Durtle Emberglow - Home Assistant integration

Unofficial third-party integration. Install as a custom component (copy
`custom_components/durtle_emberglow` into your HA `config/` directory, or add
this repository to HACS as a custom integration repository).

The integration polls the Durtle Emberglow container at
`http://<host>:8787` (default port) and exposes:

- Sensors: Reviews available, Lessons available, Next reviews at, Level, Username
- Binary sensors: Reviews due, Lessons available, On vacation

Set `api_key` in the config flow if your container sets `DURTLE_API_KEY`.
