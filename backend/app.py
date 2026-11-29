from pathlib import Path
import json
import joblib
import pandas as pd
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

RAIZ = Path(__file__).resolve().parent.parent
PASTA = RAIZ / "dados_preparados"

# Carrega o modelo (pipeline: padronização + SVM) e a ordem das colunas
modelo = joblib.load(PASTA / "modelo_final.pkl")
info = json.loads((PASTA / "modelo_info.json").read_text(encoding="utf-8"))
COLUNAS = info["colunas_entrada"]

NUMERICAS = ["Age", "Income", "AdSpend", "ClickThroughRate", "WebsiteVisits", "PagesPerVisit",
             "TimeOnSite", "SocialShares", "EmailOpens", "EmailClicks", "PreviousPurchases", "LoyaltyPoints"]
CATEGORICAS = ["Gender", "CampaignChannel", "CampaignType"]
MEDIANAS = pd.read_csv(RAIZ / "digital_marketing_campaign_dataset.csv")[NUMERICAS].median().to_dict()

NOMES = {
    "Age": "Idade", "Income": "Renda", "AdSpend": "Gasto com anúncios", "ClickThroughRate": "Taxa de cliques",
    "WebsiteVisits": "Visitas ao site", "PagesPerVisit": "Páginas por visita", "TimeOnSite": "Tempo no site",
    "SocialShares": "Compartilhamentos", "EmailOpens": "Aberturas de e-mail", "EmailClicks": "Cliques em e-mail",
    "PreviousPurchases": "Compras anteriores", "LoyaltyPoints": "Pontos de fidelidade",
}


def montar_linha(c: dict) -> pd.DataFrame:
    """Repete a MESMA receita do notebook: colunas na mesma ordem e One-Hot com drop_first."""
    linha = dict.fromkeys(COLUNAS, 0)
    for col in NUMERICAS:
        if col in linha:
            linha[col] = float(c[col])
    for col in CATEGORICAS:
        dummy = f"{col}_{c[col]}"
        if dummy in linha:          # a categoria de referência (removida no drop_first) fica toda em 0
            linha[dummy] = 1
    return pd.DataFrame([linha], columns=COLUNAS)


def prob_nao_converter(c: dict) -> float:
    return float(modelo.predict_proba(montar_linha(c))[0, 1])   # classe 1 = NÃO converteu


app = FastAPI(title="Converta AI - API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/")
def status():
    return {"status": "ok", "modelo": info["modelo"]}


@app.post("/predict")
def predict(cliente: dict):
    p = prob_nao_converter(cliente)

    # Fatores: quanto o risco muda se a variável voltasse ao valor típico (mediana) da base
    fatores = []
    for col in NUMERICAS:
        if col not in COLUNAS:
            continue
        delta = p - prob_nao_converter({**cliente, col: MEDIANAS[col]})
        if abs(delta) >= 0.01:
            fatores.append({"label": f"{NOMES[col]} ({cliente[col]})", "delta": round(delta, 3)})
    fatores.sort(key=lambda f: abs(f["delta"]), reverse=True)

    classe = int(modelo.predict(montar_linha(cliente))[0])
    return {"pNotConvert": p, "classe": classe, "factors": fatores[:5]}
