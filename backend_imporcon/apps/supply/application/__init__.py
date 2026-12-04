"""
Capa de aplicación — Abastecimiento e Importaciones.

Coordina los casos de uso: recibe DTOs de la presentación, llama al dominio y devuelve
DTOs de salida. Es la capa que conoce los casos de uso completos —crear un pedido,
pasar a gestión con el agente, cotizar— y por eso es la que se prueba de punta a
punta contra la base.

No importa Django. Todo lo técnico entra por los contratos de `interfaces.py`, que es
lo que permite construir el servicio entero con repositorios de prueba.
"""