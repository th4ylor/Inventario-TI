import os
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / ".env")
from inventory.app import create_app

aplicacao = create_app()

if __name__ == "__main__":
    from waitress import serve
    porta = int(os.environ.get("PORT", "8790"))
    anfitriao = os.environ.get("HOST", "127.0.0.1")
    print(f"Inventário de TI disponível em http://{anfitriao}:{porta}", flush=True)
    serve(aplicacao, host=anfitriao, port=porta, threads=8, max_request_body_size=12 * 1024 * 1024, clear_untrusted_proxy_headers=True)
