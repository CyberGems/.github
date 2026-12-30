[English](README.md) · **Español**

# Archivos de comunidad de CyberGems

Este repositorio contiene la guía de contribución, la política de seguridad, el código de conducta y las plantillas de issues y pull requests que aplican a todos los repositorios de CyberGems.

Los estándares de suite que siguen describen las 14 apps públicas. Los proyectos privados y los prototipos quedan excluidos de estos documentos y de cualquier otro documento compartido de la suite.

GitHub trata un repositorio público llamado `.github` como la fuente por defecto de archivos de salud de comunidad para toda la cuenta. Un repositorio que incluye su propia copia de un archivo tiene prioridad; el resto recurre a este.

## Qué hay aquí

| Archivo | Para qué sirve |
|---|---|
| `CONTRIBUTING.md` | Cómo reportar un bug, abrir un pull request y escribir commits |
| `GIT-WORKFLOW.md` | Equivalente público de las reglas Git privadas de `AGENTS.md`: ramas, PR, checks y merges |
| `RELEASE_PROCESS.md` | Cómo preparar, etiquetar y publicar un release |
| `SUITE-CLOSE.md` | Estándar del diálogo de primer cierre, inventario por app y checklist de migración |
| `SUITE-TEXT-MENU.md` | Estándar del menú de texto tematizado, componentes y guards por app |
| `SECURITY.md` | Cómo reportar una vulnerabilidad en privado, y qué está en alcance |
| `CODE_OF_CONDUCT.md` | Comportamiento esperado y la escala de sanciones (Contributor Covenant 2.1) |
| `PULL_REQUEST_TEMPLATE.md` | El cuerpo que se precarga al abrir un pull request |
| `.github/ISSUE_TEMPLATE/bug_report.yml` | Formulario obligatorio de reporte de bug |
| `.github/ISSUE_TEMPLATE/feature_request.yml` | Formulario obligatorio de solicitud de función |
| `.github/ISSUE_TEMPLATE/config.yml` | Ajustes del selector de plantillas y enlaces de contacto |
| `scripts/validate_issue_forms.py` | Comprueba los formularios contra las reglas de GitHub |
| `.github/workflows/validate-issue-forms.yml` | Ejecuta esa comprobación en cada push y pull request |
| `scripts/check_license.py` | Comprueba que los README, las insignias y los metadatos mantienen la licencia GPL-3.0-only |
| `.github/workflows/license-check.yml` | Flujo de trabajo reutilizable que ejecuta esa comprobación en un repositorio de app |
| `scripts/check_line_endings.py` | Detecta CRLF en archivos rastreados modificados y los normaliza a LF |
| `scripts/apply_line_endings_guard.py` | Reaplica hooks, atributos LF y `.editorconfig` tras restaurar el backup o añadir un repositorio |
| `.githooks/` | Despachadores compartidos de pre-commit y commit-msg usados en las copias locales de la suite |
| `AI-DISCLOSURE.md` | Plantilla EN de la declaración de uso de IA |
| `AI-DISCLOSURE.es.md` | Plantilla ES de la misma declaración |

## Dónde va cada archivo

La ubicación importa, y dos de ellas no son lo que la intuición sugiere:

- `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md` y `PULL_REQUEST_TEMPLATE.md` viven en la **raíz** de este repositorio.
- Los formularios de issue **no**. Deben estar en **`.github/ISSUE_TEMPLATE/`** dentro de este repositorio. Las plantillas colocadas en la raíz se ignoran y nunca aparecen en el selector de issues, sin ningún error en ningún sitio.

Si un repositorio define alguna de sus propias plantillas de issue, GitHub ignora la carpeta `ISSUE_TEMPLATE` por defecto para ese repositorio, así que las sobrescrituras son todo o nada.

## Flujo de Git

`GIT-WORKFLOW.md` es el equivalente público de las reglas Git privadas de `AGENTS.md`. Recoge el flujo de ramas, PR, checks requeridos y merges usado en toda la suite. Los agentes y mantenedores no deben hacer push directo a la rama por defecto, aunque no haya protección configurada.

## Plantilla de declaración de IA

A diferencia de los archivos de salud de comunidad anteriores, `AI-DISCLOSURE.md` y `AI-DISCLOSURE.es.md` **no** se aplican automáticamente a otros repositorios. Copia ambos archivos en la raíz de cada repositorio de app y enlázalos desde los dos README. Sustituye `{{App}}` en ambos archivos por el nombre de la app, por ejemplo `CyberSnap`. No dejes el marcador de posición en un repositorio publicado.

`{{App}}` aparece dos veces: como sujeto del primer párrafo y en la frase que dice que la app no incluye funciones de IA propias. Esa frase es el valor por defecto. Si una app incluye funciones de IA, sustitúyela por una declaración breve de qué se ejecuta, cuándo y a dónde van los datos; `CyberPaste` es la redacción de referencia.

Añade una línea bajo `## 📄 Licencia` en `README.es.md` y bajo `## 📄 License` en `README.md`. No añadas un encabezado de nivel 2: los README de las apps permiten exactamente 13.

```markdown
This project uses AI coding assistants. See [AI disclosure](AI-DISCLOSURE.md).
```

```markdown
Este proyecto usa asistentes de programación con IA. Consulta la [declaración de uso de IA](AI-DISCLOSURE.es.md).
```

El texto maestro está bajo GPL-3.0-only, como el resto de este repositorio. Habla de «la licencia del repositorio» para seguir siendo exacto al copiarlo en otro repositorio.

## Cómo cambiar estos archivos

Edita el archivo en una rama propia, abre una PR y mergerízala cuando pasen los checks. El cambio aplica entonces a todos los repositorios que no lo sobrescriban. Nada se copia a los repositorios individuales, así que un arreglo aquí lo arregla en todos a la vez.

Los formularios de issue se validan con `.github/workflows/validate-issue-forms.yml`. GitHub descarta en silencio un formulario cuyo YAML es inválido o rompe el esquema del formulario, así que una plantilla puede estar rota y aun así verse bien en el repositorio. Ejecuta la misma comprobación en local con:

```bash
python3 -m pip install pyyaml
python3 scripts/validate_issue_forms.py
```

La redacción de la licencia la comprueba `scripts/check_license.py`. Falla cuando un README, una insignia o un archivo de metadatos dice `GPLv3` o pierde `GPL-3.0-only`. Los repositorios de app lo ejecutan con `.github/workflows/license-check.yml`; este repositorio lo ejecuta con `--expect=MIT`. Ejecútalo en local con: <!-- license-check: allow -->

```bash
python3 scripts/check_license.py .
```

## Licencia

Los textos y plantillas de este repositorio están disponibles bajo los términos de la Licencia Pública General GNU v3.0 únicamente (GPL-3.0-only). Consulta [`LICENSE`](LICENSE) para el texto completo de la licencia.
