"""Prepara el Transformer para que quepa en 512 MB de RAM (plan gratis de Render).

El modelo paraphrase-multilingual-MiniLM-L12-v2 tiene 118 millones de
parámetros, pero 96 millones son solo la tabla de vocabulario: 250 mil
palabras/piezas × 384 números. Cargada entera ocupa casi 400 MB.

Lo que hace este script:
  1. Descarga el modelo ONNX original (32 bits) y su tokenizador
     SentencePiece (el tokenizer.json normal ocupa ~300 MB de RAM).
  2. Saca la tabla de vocabulario del grafo y la guarda aparte en disco
     (vocabulario.npy, 16 bits).
  3. Guarda el resto del Transformer (las 12 capas de atención) en
     codificador.onnx, que recibe los vectores de las palabras ya buscados.

Al usarlo, la tabla se abre con np.load(mmap_mode="r"): el sistema operativo
lee del disco SOLO las filas de las palabras de cada consulta. Así la red
completa usa ~200 MB en lugar de ~700 MB y da los mismos resultados.

    python -m app.preparar_modelo
"""

import shutil

import numpy as np
import onnx
from huggingface_hub import hf_hub_download
from onnx import TensorProto, helper, numpy_helper

from app import config

REPO = "Xenova/paraphrase-multilingual-MiniLM-L12-v2"  # versión ONNX
REPO_TOKENIZADOR = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
TABLA = "embeddings.word_embeddings.weight"
CARPETA = config.CARPETA_MODELOS / "transformer"


def preparar() -> None:
    if (CARPETA / "codificador.onnx").exists():
        return
    CARPETA.mkdir(parents=True, exist_ok=True)
    descargas = config.CARPETA_MODELOS / "descargas"
    original = hf_hub_download(REPO, "onnx/model.onnx", cache_dir=descargas)
    # El tokenizador de SentencePiece da las mismas piezas que tokenizer.json
    # pero usa ~5 MB de RAM en lugar de ~300 MB
    tokenizador = hf_hub_download(REPO_TOKENIZADOR, "sentencepiece.bpe.model", cache_dir=descargas)

    modelo = onnx.load(original)
    grafo = modelo.graph

    # 1) Separar la tabla de vocabulario
    tabla = next(i for i in grafo.initializer if i.name == TABLA)
    np.save(CARPETA / "vocabulario.npy", numpy_helper.to_array(tabla).astype(np.float16))
    grafo.initializer.remove(tabla)

    # 2) Quitar el nodo que buscaba en la tabla; su salida pasa a ser una entrada
    nodo = next(n for n in grafo.node if n.op_type == "Gather" and n.input[0] == TABLA)
    salida = nodo.output[0]
    grafo.node.remove(nodo)
    grafo.input.append(helper.make_tensor_value_info(salida, TensorProto.FLOAT, ["lote", "largo", 384]))

    onnx.checker.check_model(modelo)
    onnx.save(modelo, CARPETA / "codificador.onnx")
    shutil.copy(tokenizador, CARPETA / "sentencepiece.bpe.model")
    (CARPETA / "entrada_vectores.txt").write_text(salida)
    shutil.rmtree(descargas, ignore_errors=True)
    print("Transformer preparado en", CARPETA)


if __name__ == "__main__":
    preparar()
