"""Entrena el clasificador MLP de la red neuronal y lo guarda en
modelo/clasificador.joblib (ese archivo se sube con el proyecto a Render).

    python entrenar/generar_datos.py      # crea los pares de ejemplo
    python entrenar/entrenar_red.py       # entrena y muestra resultados

Arquitectura:
    8 señales -> normalización (StandardScaler) -> 16 neuronas (ReLU)
              -> 8 neuronas (ReLU) -> 1 neurona (sigmoide)
Optimizador Adam, función de pérdida: entropía cruzada (log-loss),
regularización L2 (alpha) para no memorizar.

Para que la prueba sea honesta, los productos de prueba NUNCA se ven en el
entrenamiento (se separan por grupo de producto, no por fila)."""

import csv
import sys
from pathlib import Path

import joblib
import numpy as np
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import GroupKFold, GroupShuffleSplit
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config, red_neuronal  # noqa: E402

CARPETA = Path(__file__).parent


def leer_pares() -> list[dict]:
    filas = []
    for nombre in ("datos_pares.csv", "datos_reales.csv"):
        archivo = CARPETA / nombre
        if archivo.exists():
            with archivo.open(encoding="utf-8") as f:
                filas += list(csv.DictReader(f))
            print(f"Leído {archivo.name}")
    if not filas:
        raise SystemExit("No hay datos. Corra primero: python entrenar/generar_datos.py")
    return filas


def a_matriz(filas: list[dict]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    textos = sorted({f["consulta"] for f in filas} | {f["titulo"] for f in filas})
    print(f"Calculando vectores de {len(textos)} textos con {config.EMBEDDING_MODEL} …")
    vec = dict(zip(textos, red_neuronal.vectorizar(textos)))
    X = np.array([
        red_neuronal.senales(f["consulta"], f["titulo"], float(vec[f["consulta"]] @ vec[f["titulo"]]))
        for f in filas
    ])
    y = np.array([int(f["etiqueta"]) for f in filas])
    grupos = np.array([f.get("grupo") or f["consulta"] for f in filas])
    return X, y, grupos


def nueva_red() -> Pipeline:
    # StandardScaler: lleva cada señal a media 0 y desviación 1 para que
    # ninguna domine solo por estar en otra escala
    return make_pipeline(StandardScaler(), MLPClassifier(
        hidden_layer_sizes=(16, 8),
        activation="relu",
        solver="adam",
        alpha=1e-2,           # regularización L2 para no memorizar
        learning_rate_init=1e-3,
        max_iter=1000,
        random_state=42,
    ))


def guardar_curva(red: Pipeline) -> None:
    red = red[-1]
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("(Instale matplotlib para guardar la gráfica de la pérdida)")
        return
    fig, ax1 = plt.subplots(figsize=(7, 4))
    ax1.plot(red.loss_curve_, color="#1f7a4f", label="pérdida (entrenamiento)")
    ax1.set_xlabel("época")
    ax1.set_ylabel("pérdida (log-loss)")
    ax1.legend()
    ax1.set_title("Entrenamiento del clasificador MLP")
    fig.tight_layout()
    salida = CARPETA / "curva_entrenamiento.png"
    fig.savefig(salida, dpi=120)
    print(f"Gráfica guardada en {salida}")


def principal():
    filas = leer_pares()
    X, y, grupos = a_matriz(filas)
    print(f"{len(y)} pares, {X.shape[1]} entradas por par, {y.mean():.0%} positivos")

    # 1) Prueba honesta, validación cruzada por producto: se divide en 4 partes
    #    y en cada vuelta los productos de prueba NUNCA se vieron al entrenar
    red_acc, coseno_acc = [], []
    for entreno, prueba in GroupKFold(n_splits=4).split(X, y, grupos):
        red = nueva_red().fit(X[entreno], y[entreno])
        red_acc.append(accuracy_score(y[prueba], red.predict(X[prueba])))
        # Línea base: solo el coseno, con el mejor umbral elegido en el entrenamiento
        umbral = max((accuracy_score(y[entreno], X[entreno, 0] >= u), u) for u in np.arange(0.2, 0.9, 0.01))[1]
        coseno_acc.append(accuracy_score(y[prueba], X[prueba, 0] >= umbral))
    print(f"\nValidación cruzada (4 vueltas, productos nunca vistos):")
    print(f"  Red neuronal (MLP):        {np.mean(red_acc):.1%}  (±{np.std(red_acc):.1%})")
    print(f"  Solo coseno (línea base):  {np.mean(coseno_acc):.1%}  (±{np.std(coseno_acc):.1%})")

    # Detalle de una división: 25 % de los productos fuera del entrenamiento
    entreno, prueba = next(GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=7).split(X, y, grupos))
    red = nueva_red().fit(X[entreno], y[entreno])
    pred = red.predict(X[prueba])
    print(f"\nDetalle de una división (épocas: {red[-1].n_iter_}):")
    print("Matriz de confusión [[VN FP] [FN VP]]:\n", confusion_matrix(y[prueba], pred))
    print(classification_report(y[prueba], pred, target_names=["no es el producto", "sí es el producto"]))
    guardar_curva(red)

    # 2) Modelo final: se entrena con TODOS los datos y se guarda
    final = nueva_red().fit(X, y)
    config.CARPETA_MODELOS.mkdir(exist_ok=True)
    joblib.dump({"modelo": final, "embedding_model": config.EMBEDDING_MODEL}, config.ARCHIVO_CLASIFICADOR)
    print(f"\nModelo guardado en {config.ARCHIVO_CLASIFICADOR}")


if __name__ == "__main__":
    principal()
