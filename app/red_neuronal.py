"""LA RED NEURONAL PROPIA DEL PROYECTO.

Problema que resuelve: cuando alguien busca "audífonos sony", las tiendas
devuelven también fundas, cables y otros modelos. Hay que saber qué resultado
es de verdad el producto pedido, aunque esté escrito distinto o en inglés.

Funciona en dos capas:

1. Codificador (Transformer tipo BERT, ya entrenado):
   paraphrase-multilingual-MiniLM-L12-v2. Tiene 12 capas de atención y
   convierte cualquier texto, en español o inglés, en un vector de 384
   números. Textos con el mismo significado quedan con vectores parecidos.
   Corre en el servidor con ONNX Runtime, sin internet (ver
   app/preparar_modelo.py para cómo se hizo caber en 512 MB de RAM).

2. Clasificador MLP (perceptrón multicapa, ENTRENADO POR NOSOTROS):
   recibe 8 señales de cada par (consulta, título) -ver senales()-, la
   principal es la similitud coseno de los vectores del Transformer:
   8 entradas -> 16 neuronas (ReLU) -> 8 neuronas (ReLU) -> 1 (sigmoide)
   = probabilidad de que el resultado SEA el producto pedido.
   Se entrena con entrenar/entrenar_red.py usando pares etiquetados.

   ¿Por qué 8 señales y no los 384 números completos? Lo probamos: con tan
   pocos productos de entrenamiento, la red con 769 entradas memorizaba los
   títulos (ver README, "Decisiones"). Con 8 señales generaliza a productos
   que nunca vio: 97 % frente a 82 % usando solo el coseno.

Si todavía no se ha entrenado el MLP, se usa solo la similitud coseno.

Para descargar y preparar el codificador antes de desplegar:
    python -m app.red_neuronal --descargar
Para probarlo:
    python -m app.red_neuronal "audífonos sony"
"""

import re
import sys
import threading
import unicodedata

import joblib
import numpy as np

from app import config

_lock = threading.Lock()
_codificador = None
_clasificador = None
_clasificador_cargado = False


class Codificador:
    """El Transformer MiniLM corriendo con ONNX Runtime.
    texto -> piezas (tokenizador) -> vector de cada pieza (tabla en disco)
          -> 12 capas de atención -> promedio de las piezas -> vector de 384"""

    def __init__(self, carpeta):
        import onnxruntime as ort
        import sentencepiece

        self.piezas = sentencepiece.SentencePieceProcessor(model_file=str(carpeta / "sentencepiece.bpe.model"))
        # mmap: solo se leen del disco las filas de las palabras usadas
        self.vocabulario = np.load(carpeta / "vocabulario.npy", mmap_mode="r")
        self.entrada_vectores = (carpeta / "entrada_vectores.txt").read_text().strip()
        opciones = ort.SessionOptions()
        opciones.intra_op_num_threads = 1
        opciones.enable_cpu_mem_arena = False
        self.sesion = ort.InferenceSession(str(carpeta / "codificador.onnx"), opciones, providers=["CPUExecutionProvider"])

    def tokenizar(self, textos: list[str], largo_max: int = 128) -> tuple[np.ndarray, np.ndarray]:
        """Igual que el tokenizador de XLM-RoBERTa: <s>=0, relleno=1, </s>=2,
        desconocida=3, y las demás piezas corridas en 1."""
        listas = [[0] + [p + 1 if p else 3 for p in self.piezas.encode(t)][: largo_max - 2] + [2] for t in textos]
        largo = max(len(l) for l in listas)
        ids = np.ones((len(listas), largo), dtype=np.int64)
        mascara = np.zeros((len(listas), largo), dtype=np.int64)
        for fila, l in enumerate(listas):
            ids[fila, : len(l)] = l
            mascara[fila, : len(l)] = 1
        return ids, mascara

    def embed(self, textos: list[str], lote: int = 32) -> np.ndarray:
        salida = []
        for i in range(0, len(textos), lote):
            ids, mascara = self.tokenizar(textos[i : i + lote])
            ocultos = self.sesion.run(None, {
                "input_ids": ids,
                "attention_mask": mascara,
                "token_type_ids": np.zeros_like(ids),
                self.entrada_vectores: self.vocabulario[ids].astype(np.float32),
            })[0]
            # Promedio de las piezas reales (sin contar el relleno)
            m = mascara[..., None].astype(np.float32)
            salida.append((ocultos * m).sum(axis=1) / np.maximum(m.sum(axis=1), 1e-9))
        return np.vstack(salida)


def codificador() -> Codificador:
    """Carga el Transformer una sola vez (tarda unos segundos)."""
    global _codificador
    with _lock:
        if _codificador is None:
            from app.preparar_modelo import CARPETA, preparar

            preparar()  # no hace nada si ya está listo
            _codificador = Codificador(CARPETA)
    return _codificador


def clasificador():
    """Carga el MLP entrenado, si existe y fue hecho con el mismo codificador."""
    global _clasificador, _clasificador_cargado
    with _lock:
        if not _clasificador_cargado:
            _clasificador_cargado = True
            if config.ARCHIVO_CLASIFICADOR.exists():
                paquete = joblib.load(config.ARCHIVO_CLASIFICADOR)
                if paquete.get("embedding_model") == config.EMBEDDING_MODEL:
                    _clasificador = paquete["modelo"]
                else:
                    print("[red] El MLP se entrenó con otro codificador; uso solo coseno.")
    return _clasificador


def vectorizar(textos: list[str]) -> np.ndarray:
    vectores = codificador().embed(textos)
    normas = np.linalg.norm(vectores, axis=1, keepdims=True)
    return vectores / np.maximum(normas, 1e-9)


# Palabras que delatan un accesorio o repuesto (español e inglés)
ACCESORIOS = {
    "funda", "case", "cover", "cargador", "charger", "cable", "protector", "repuesto",
    "replacement", "soporte", "mount", "skin", "sticker", "estuche", "bag", "correa",
    "strap", "band", "manual", "bateria", "battery", "control", "remoto", "remote",
    "almohadillas", "pads", "adaptador", "adapter", "mica", "vidrio", "templado",
    "tempered", "decal", "holder", "stand",
}
CONECTORES = {"para", "for", "compatible", "compatibles"}
NOMBRES_SENALES = [
    "similitud del Transformer (coseno)", "palabras en común (Jaccard)",
    "palabras de la consulta presentes", "la consulta trae código de modelo",
    "códigos de modelo que coinciden", "título con palabra de accesorio",
    "título con 'para/for/compatible'", "largo relativo del título",
]


def _normalizar(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()


def _palabras(texto: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", _normalizar(texto)))


def _codigos(palabras: set[str]) -> set[str]:
    """Palabras con números: wh-1000xm5, 600w, s24, 128gb..."""
    return {re.sub(r"[^a-z0-9]", "", p) for p in palabras if re.search(r"\d", p)}


def senales(consulta: str, titulo: str, coseno: float) -> list[float]:
    """Las 8 entradas de la red para un par (consulta, título)."""
    pc, pt = _palabras(consulta), _palabras(titulo)
    codigos = _codigos(pc)
    titulo_junto = re.sub(r"[^a-z0-9]", "", _normalizar(titulo))
    return [
        coseno,
        len(pc & pt) / max(len(pc | pt), 1),
        len(pc & pt) / max(len(pc), 1),
        1.0 if codigos else 0.0,
        sum(c in titulo_junto for c in codigos) / len(codigos) if codigos else 0.0,
        1.0 if (pt & ACCESORIOS) - pc else 0.0,
        1.0 if (pt & CONECTORES) - pc else 0.0,
        min(len(pt) / max(len(pc), 1), 5) / 5,
    ]


def probabilidades(consulta: str, titulos: list[str]) -> list[float]:
    """Probabilidad (0 a 1) de que cada título sea el producto buscado."""
    if not titulos:
        return []
    vectores = vectorizar([consulta] + titulos)
    cosenos = vectores[1:] @ vectores[0]
    mlp = clasificador()
    if mlp is None:
        # Sin MLP: el coseno va de -1 a 1; lo llevamos a 0..1 de forma aproximada
        return np.clip((cosenos - 0.2) / 0.5, 0, 1).round(3).tolist()
    entrada = np.array([senales(consulta, t, float(c)) for t, c in zip(titulos, cosenos)])
    return mlp.predict_proba(entrada)[:, 1].round(3).tolist()


def metodo() -> str:
    return "Transformer MiniLM + MLP entrenado" if clasificador() is not None else "Transformer MiniLM + similitud coseno"


if __name__ == "__main__":
    if "--descargar" in sys.argv:
        codificador()
        print("Codificador listo")
        print("Método:", metodo())
    else:
        consulta = sys.argv[1] if len(sys.argv) > 1 else "audífonos sony inalámbricos"
        ejemplos = [
            "Sony WH-1000XM5 Wireless Noise Canceling Headphones",
            "Funda rígida para audífonos Sony WH-1000XM5",
            "Licuadora Oster 600 W",
        ]
        print("Método:", metodo())
        for titulo, p in zip(ejemplos, probabilidades(consulta, ejemplos)):
            print(f"{p:5.2f}  {titulo}")
