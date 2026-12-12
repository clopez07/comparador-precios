"""Genera pares (consulta, título, etiqueta) para entrenar el clasificador.
  etiqueta 1 = el título SÍ es el producto buscado
  etiqueta 0 = es un accesorio, un repuesto u otro producto

Son datos de ejemplo armados a mano para empezar. Para mejorar la red,
agreguen a entrenar/datos_reales.csv pares sacados de búsquedas reales
(mismas columnas) y vuelvan a entrenar.

    python entrenar/generar_datos.py
"""

import csv
import random
from pathlib import Path

random.seed(42)
SALIDA = Path(__file__).parent / "datos_pares.csv"

# producto: consultas como las escribiría alguien, y títulos como los
# publican las tiendas (en inglés y español)
PRODUCTOS = {
    "sony_xm5": {
        "consultas": ["audífonos sony inalámbricos", "sony wh-1000xm5", "audifonos sony cancelacion de ruido"],
        "titulos": ["Sony WH-1000XM5 Wireless Noise Canceling Headphones", "Sony WH1000XM5 Auriculares Inalámbricos con Cancelación de Ruido", "SONY WH-1000XM5 Bluetooth Over-Ear Headphones Black"],
        "nombre": "Sony WH-1000XM5",
    },
    "airpods": {
        "consultas": ["airpods pro 2", "audífonos apple airpods pro", "airpods segunda generacion"],
        "titulos": ["Apple AirPods Pro (2nd Generation) Wireless Earbuds USB-C", "Apple AirPods Pro 2 con estuche de carga MagSafe", "AirPods Pro 2nd Gen Active Noise Cancellation"],
        "nombre": "AirPods Pro 2",
    },
    "iphone15": {
        "consultas": ["iphone 15 128gb", "celular iphone 15", "apple iphone 15"],
        "titulos": ["Apple iPhone 15, 128GB, Black - Unlocked (Renewed)", "iPhone 15 128 GB Azul Desbloqueado", "Apple iPhone 15 128GB 5G Smartphone"],
        "nombre": "iPhone 15",
    },
    "galaxy_s24": {
        "consultas": ["samsung galaxy s24", "celular samsung s24 256gb", "galaxy s24 desbloqueado"],
        "titulos": ["SAMSUNG Galaxy S24 Cell Phone, 256GB, Unlocked Android", "Samsung Galaxy S24 5G 256 GB Negro", "Galaxy S24 SM-S921U 256GB Factory Unlocked"],
        "nombre": "Galaxy S24",
    },
    "freidora_ninja": {
        "consultas": ["freidora de aire ninja", "air fryer ninja 4 qt", "freidora sin aceite ninja"],
        "titulos": ["Ninja AF101 Air Fryer, 4 Quart, Grey", "Freidora de Aire Ninja 4 Litros AF101", "Ninja Air Fryer AF101 Crisp, Roast, Reheat"],
        "nombre": "freidora Ninja",
    },
    "licuadora_oster": {
        "consultas": ["licuadora oster 600w", "licuadora oster", "blender oster 6 velocidades"],
        "titulos": ["Oster Classic Blender 600 Watt 6 Cup Glass Jar", "Licuadora Oster 600 W con vaso de vidrio", "Oster 10-Speed Blender with Glass Jar Black"],
        "nombre": "licuadora Oster",
    },
    "macbook_air": {
        "consultas": ["macbook air m2", "laptop apple macbook air", "macbook air 13 pulgadas"],
        "titulos": ["Apple 2022 MacBook Air Laptop with M2 chip 13.6-inch", "MacBook Air M2 13 pulgadas 8GB 256GB SSD", "Apple MacBook Air 13 M2 Midnight 256GB"],
        "nombre": "MacBook Air",
    },
    "laptop_lenovo": {
        "consultas": ["laptop lenovo ideapad 16gb ram", "lenovo ideapad 3", "computadora portatil lenovo"],
        "titulos": ["Lenovo IdeaPad 3 15.6 Laptop Intel Core i5 16GB RAM 512GB SSD", "Laptop Lenovo IdeaPad 3 Ryzen 5 16 GB RAM", "Lenovo IdeaPad Slim 3 Notebook 16GB 512GB"],
        "nombre": "Lenovo IdeaPad",
    },
    "apple_watch": {
        "consultas": ["apple watch series 9", "reloj inteligente apple", "smartwatch apple 45mm"],
        "titulos": ["Apple Watch Series 9 GPS 45mm Smartwatch Midnight Aluminum", "Reloj Apple Watch Serie 9 45 mm GPS", "Apple Watch S9 GPS 41mm Pink Sport Band"],
        "nombre": "Apple Watch",
    },
    "galaxy_watch": {
        "consultas": ["samsung galaxy watch 6", "reloj samsung inteligente", "smartwatch galaxy watch"],
        "titulos": ["SAMSUNG Galaxy Watch 6 44mm Bluetooth Smartwatch", "Samsung Galaxy Watch6 Reloj Inteligente 40 mm", "Galaxy Watch 6 Classic 47mm LTE"],
        "nombre": "Galaxy Watch",
    },
    "tv_tcl": {
        "consultas": ["televisor tcl 55 pulgadas", "smart tv tcl 4k", "pantalla tcl 55"],
        "titulos": ["TCL 55-Inch Class S4 4K LED Smart TV with Google TV", "Televisor TCL 55 pulgadas 4K UHD Smart TV", "TCL 55S450G 55 4K Ultra HD Smart Google TV"],
        "nombre": "TV TCL 55",
    },
    "ps5": {
        "consultas": ["playstation 5", "consola ps5 slim", "ps5 digital"],
        "titulos": ["PlayStation 5 Console Slim Digital Edition", "Consola Sony PlayStation 5 Slim 1TB", "Sony PS5 Slim Disc Console 1TB White"],
        "nombre": "PS5",
    },
    "nintendo_switch": {
        "consultas": ["nintendo switch oled", "consola nintendo switch", "switch oled blanco"],
        "titulos": ["Nintendo Switch OLED Model with White Joy-Con", "Consola Nintendo Switch Modelo OLED 64GB", "Nintendo Switch OLED Neon Red/Blue"],
        "nombre": "Nintendo Switch",
    },
    "kindle": {
        "consultas": ["kindle paperwhite", "lector de libros kindle", "amazon kindle 16gb"],
        "titulos": ["Amazon Kindle Paperwhite 16GB 6.8 display", "Kindle Paperwhite 16 GB resistente al agua", "All-new Amazon Kindle Paperwhite Signature Edition 32GB"],
        "nombre": "Kindle",
    },
    "jbl_flip": {
        "consultas": ["bocina jbl flip 6", "parlante bluetooth jbl", "jbl flip 6 portatil"],
        "titulos": ["JBL Flip 6 Portable Waterproof Bluetooth Speaker Black", "Bocina JBL Flip 6 Bluetooth a prueba de agua", "JBL FLIP 6 Wireless Speaker IP67 Blue"],
        "nombre": "JBL Flip 6",
    },
    "cafetera": {
        "consultas": ["cafetera nespresso", "maquina de cafe nespresso vertuo", "cafetera de capsulas nespresso"],
        "titulos": ["Nespresso Vertuo Next Coffee and Espresso Machine by Breville", "Cafetera Nespresso Vertuo Pop de cápsulas", "Nespresso VertuoPlus Coffee Machine Grey"],
        "nombre": "Nespresso",
    },
    "tenis_nike": {
        "consultas": ["tenis nike air force 1", "zapatos nike air force", "nike af1 blancos"],
        "titulos": ["Nike Air Force 1 '07 Men's Shoes White", "Tenis Nike Air Force 1 Blancos para Hombre", "Nike AF1 Low Sneakers Triple White"],
        "nombre": "Nike Air Force 1",
    },
    "ipad": {
        "consultas": ["ipad 10 generacion", "tablet apple ipad", "ipad 64gb wifi"],
        "titulos": ["Apple iPad 10.9-inch 10th Generation Wi-Fi 64GB Blue", "iPad 10.ª generación 64 GB Wi-Fi Plata", "Apple iPad (10th Gen) 64GB WiFi Tablet"],
        "nombre": "iPad",
    },
    "mouse_logitech": {
        "consultas": ["mouse logitech mx master 3s", "raton inalambrico logitech", "logitech mx master"],
        "titulos": ["Logitech MX Master 3S Wireless Performance Mouse", "Mouse Logitech MX Master 3S Inalámbrico", "Logitech MX Master 3S Bluetooth Mouse Graphite"],
        "nombre": "MX Master 3S",
    },
    "monitor_lg": {
        "consultas": ["monitor lg 27 pulgadas", "monitor lg ultragear 144hz", "pantalla para pc lg 27"],
        "titulos": ["LG 27GN800-B UltraGear 27 Inch QHD 144Hz Gaming Monitor", "Monitor LG UltraGear 27 pulgadas 144 Hz", "LG 27 UltraGear QHD IPS 1ms Monitor"],
        "nombre": "Monitor LG 27",
    },
    "aspiradora": {
        "consultas": ["aspiradora robot roomba", "roomba irobot", "robot aspirador irobot"],
        "titulos": ["iRobot Roomba 694 Robot Vacuum Wi-Fi Connectivity", "Aspiradora Robot iRobot Roomba 694", "iRobot Roomba Combo j5 Robot Vacuum and Mop"],
        "nombre": "Roomba",
    },
    "gopro": {
        "consultas": ["camara gopro hero 12", "gopro hero12 black", "camara de accion gopro"],
        "titulos": ["GoPro HERO12 Black Waterproof Action Camera 5.3K", "Cámara GoPro HERO12 Black Sumergible", "GoPro HERO 12 Black Action Cam Bundle"],
        "nombre": "GoPro HERO12",
    },
    "olla_instant": {
        "consultas": ["olla instant pot", "olla de presion electrica instant pot", "instant pot 6 quart"],
        "titulos": ["Instant Pot Duo 7-in-1 Electric Pressure Cooker 6 Quart", "Olla de Presión Eléctrica Instant Pot Duo 6 Litros", "Instant Pot Duo Plus 9-in-1 6 Qt"],
        "nombre": "Instant Pot",
    },
    "teclado": {
        "consultas": ["teclado mecanico redragon", "redragon kumara", "teclado gamer redragon"],
        "titulos": ["Redragon K552 Kumara Mechanical Gaming Keyboard RGB", "Teclado Mecánico Redragon Kumara K552 Español", "Redragon K552-RGB TKL Mechanical Keyboard"],
        "nombre": "Redragon K552",
    },
}

# Accesorios y repuestos: comparten marca y modelo pero NO son el producto
ACCESORIOS = [
    "Funda protectora para {n}", "Case for {n} Hard Shell", "Cargador compatible con {n}",
    "Replacement Charging Cable for {n}", "Protector de pantalla para {n}", "Screen Protector for {n} 3 Pack",
    "Repuesto almohadillas {n}", "Soporte de pared para {n}", "Skin Sticker Decal for {n}",
    "Estuche de viaje para {n}", "Control remoto de repuesto {n}", "Batería de repuesto para {n}",
    "{n} Carrying Case Travel Bag", "Correa de silicona para {n}", "Manual de usuario {n} PDF",
]


def generar() -> list[tuple[str, str, int, str]]:
    filas = []
    claves = list(PRODUCTOS)
    for clave, p in PRODUCTOS.items():
        for consulta in p["consultas"]:
            # Positivos: el mismo producto escrito de varias formas
            for titulo in p["titulos"]:
                filas.append((consulta, titulo, 1, clave))
            # Negativos difíciles: accesorios del mismo producto
            for plantilla in random.sample(ACCESORIOS, 4):
                filas.append((consulta, plantilla.format(n=p["nombre"]), 0, clave))
            # Negativos: otros productos
            for otra in random.sample([c for c in claves if c != clave], 8):
                filas.append((consulta, random.choice(PRODUCTOS[otra]["titulos"]), 0, clave))
    return filas


if __name__ == "__main__":
    filas = generar()
    with SALIDA.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["consulta", "titulo", "etiqueta", "grupo"])
        w.writerows(filas)
    positivos = sum(f[2] for f in filas)
    print(f"{len(filas)} pares guardados en {SALIDA} ({positivos} positivos, {len(filas) - positivos} negativos)")
