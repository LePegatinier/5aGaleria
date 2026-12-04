# Pegatinier AI Dev Lab

## Propósito

Capa de revisión y control de calidad para 5a Galeria. No publica cambios ni modifica la sincronización con Notion.

## Componentes

- **CodeRabbit**: revisión de Pull Requests según `.coderabbit.yaml`.
- **GitHub Actions**: comprobación de integridad del índice público y de las imágenes referenciadas.
- **CodeQL**: análisis estático de seguridad para JavaScript/TypeScript mediante GitHub Actions.\n- **zizmor**: auditoría estática de los workflows de GitHub Actions para detectar permisos excesivos, exposición de credenciales y patrones CI/CD inseguros; se ejecuta sin API de IA y sin subir resultados a GitHub Advanced Security.
- **Aprobación humana**: requisito para cualquier integración en `main` y publicación.

## Límites operativos

- No modificar secretos, variables de entorno ni credenciales.
- No modificar `.github/workflows/sync-notion.yml`.
- No ejecutar despliegues ni publicar directamente en producción.
- No fusionar Pull Requests automáticamente.
- No convertir datos ausentes en valores inventados.
- Las coordenadas son necesarias para representar un expediente en el Mapa, no para pertenecer al Archivo.
- StrataScore solo puede calcularse con las cinco variables informadas.

## Flujo de trabajo

1. Crear una rama para cada cambio.
2. Abrir un Pull Request contra `main`.
3. Ejecutar los controles automáticos.
4. Solicitar revisión de CodeRabbit.
5. Examinar los hallazgos y resolver los relevantes.
6. Esperar aprobación humana antes de fusionar.

## Activación de CodeRabbit

1. Instalar la aplicación desde https://www.coderabbit.ai/oss.
2. Autorizar únicamente el repositorio `LePegatinier/5aGaleria`.
3. Comprobar que la aplicación lee la configuración de `.coderabbit.yaml`.
4. En Pull Requests de prueba, comprobar la revisión automática o solicitarla con `@coderabbitai review`.

## Alcance actual

La comprobación de integridad valida JSON, identificadores únicos e imágenes de expedientes publicados. En StrataScore, las matrices incompletas preexistentes se notifican como advertencias; si una PR introduce o modifica un registro con índice y matriz incompleta, el control falla. No sustituye una auditoría funcional completa ni valida el estado remoto de Notion o Vercel.\n\n## Incidencia preexistente detectada\n\nEn la revisión inicial del índice de producción, el expediente `5a-000032` presenta `strata_index = 0` con `strata_origen` vacío. Se conserva sin modificar. El control lo comunica como advertencia mientras no cambie; cualquier modificación futura de ese registro deberá completar o retirar el índice de acuerdo con la evidencia del expediente.
\n\n## Herramientas gratuitas evaluadas\n\n- **zizmor** se incorpora como auditor estático de workflows. No requiere clave de proveedor de IA ni servicio persistente.\n- **Bubo** se deja fuera de esta fase: aunque el software es MIT, requiere un CLI/modelo de IA aportado por el usuario y una ejecución mantenida; por tanto, no es coste cero garantizado en este entorno cloud. La GitHub Action del proyecto se considera experimental.\n- **CodeRabbit OSS** puede ser gratuito para repositorios públicos, sujeto a sus condiciones vigentes. La instalación de la aplicación requiere autorización explícita desde GitHub; no se ha instalado automáticamente.\n- No se añaden servicios que requieran tarjeta, suscripción o credenciales nuevas.\n