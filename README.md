# Affiliate Metrics Dashboard

Dashboard interactivo para visualizar metricas de afiliados: trials, pagos, sellers, churn, planes y segmentos.

## Como actualizar los datos

1. Exporta el CSV desde Tableau
2. Ejecuta el script de pre-procesamiento:

```bash
python build_data.py path/to/exported.csv
```

3. Haz commit y push del nuevo `data.json`
4. Vercel lo despliega automaticamente

## Desarrollo local

```bash
python -m http.server 8080
```

Abre `http://localhost:8080`

## Stack

- HTML/CSS/JS puro (sin framework)
- Chart.js v4 para graficos
- Vercel para hosting estatico
