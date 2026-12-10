import io
import tempfile
from PIL import Image
from inventory import illustration
from inventory.app import create_app
from waitress import serve

def simular_edicao_de_foto(_foto_original):
    """Gera uma imagem de exemplo para a prévia local do catálogo."""
    imagem_de_saida = io.BytesIO()
    Image.new("RGB", (250, 250), "#c1e8ff").save(imagem_de_saida, "JPEG")
    return imagem_de_saida.getvalue()

illustration.edit_image = simular_edicao_de_foto
with tempfile.TemporaryDirectory() as folder:
    app = create_app({"DATA_DIR":folder, "DATABASE":folder+"/tmp.sqlite", "PHOTO_DIR":folder+"/photos", "OPENAI_API_KEY":"simulated-test"})
    serve(app, host="127.0.0.1", port=8794)
