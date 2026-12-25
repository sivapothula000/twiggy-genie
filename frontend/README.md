# Twiggy Genie Web

React/Vite/Tailwind frontend for the Twiggy Genie REST commerce API.

## Run

```powershell
cd C:\6136\PLACEMENTS-2026\WHATSAPP\ACCIOJOB\twiggy-genie\frontend
npm install
npm run dev -- --host 127.0.0.1
```

Open `http://127.0.0.1:5173`.

The frontend uses `VITE_API_URL` if configured; it defaults to `http://127.0.0.1:8000`.
It creates a real evaluation user/token when no token exists, then loads the real restaurant and cart APIs.

## Build

```powershell
npm run build
```
