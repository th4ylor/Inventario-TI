import tempfile
from inventory.app import create_app
from waitress import serve

with tempfile.TemporaryDirectory() as folder:
    app = create_app({"DATA_DIR":folder, "DATABASE":folder+"/tmp.sqlite", "PHOTO_DIR":folder+"/photos", "OPENAI_API_KEY":"simulated-test"})
    serve(app, host="127.0.0.1", port=8794)
