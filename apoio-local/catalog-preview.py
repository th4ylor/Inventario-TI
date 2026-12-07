import io
import tempfile
from PIL import Image
from inventory import illustration
from inventory.app import create_app
from waitress import serve

def preview(_source):
    output = io.BytesIO()
    Image.new("RGB", (250, 250), "#c1e8ff").save(output, "JPEG")
    return output.getvalue()

illustration.edit_image = preview
with tempfile.TemporaryDirectory() as folder:
    app = create_app({"DATA_DIR":folder, "DATABASE":folder+"/tmp.sqlite", "PHOTO_DIR":folder+"/photos", "OPENAI_API_KEY":"simulated-test"})
    serve(app, host="127.0.0.1", port=8794)
