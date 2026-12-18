# Pruebas del actualizador

## Pruebas automáticas

Desde la carpeta raíz del proyecto, con el entorno virtual activo, ejecuta:

```powershell
python -m unittest discover -s tests -v
```

Las pruebas cubren:

- Lectura de etiquetas como `0.2.0` y `v0.2.0`.
- Comparación de versiones.
- Detección simulada de una Release más reciente.
- Detección de que la aplicación ya está actualizada.
- Respuesta cuando todavía no hay Releases publicadas.
- Rechazo de etiquetas con un formato no compatible.

El script `BUILD_WINDOWS.ps1` ejecuta estas pruebas antes de generar el portable y el instalador.

## Prueba manual en Windows

1. Ejecuta `main.py` o el ejecutable compilado.
2. Abre **Ajustes > Información > Actualizaciones**.
3. Pulsa **Buscar actualizaciones**.
4. Antes de publicar la primera Release, el resultado esperado es que todavía no hay versiones publicadas en GitHub.
5. Cuando exista una Release estable `v0.2.0`, la aplicación `0.2.0` deberá indicar que ya está actualizada.
6. Para probar el aviso de actualización disponible, publica una siguiente versión estable (por ejemplo `v0.2.1`) y comprueba desde una copia `0.2.0` que ofrece abrir la página de esa Release.

La búsqueda automática comienza unos 12 segundos después del inicio. Tras una comprobación correcta, se repite cada 24 horas mientras la aplicación permanezca abierta. Si falla por conexión, vuelve a intentarlo después de seis horas. La búsqueda manual no depende de esos intervalos.

## Alcance de esta primera etapa

El actualizador solo detecta la versión y abre la página oficial de Releases de GitHub. No descarga, reemplaza ni instala archivos por sí solo. Las versiones preliminares y los borradores no se ofrecen como actualización estable porque el endpoint `releases/latest` de GitHub devuelve la última Release publicada que no sea borrador ni preliminar.
