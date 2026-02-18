import os
import re
import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv
from datetime import datetime

load_dotenv()

DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_USER = os.getenv("DB_USER")
DB_PASS = os.getenv("DB_PASS")
DB_NAME = os.getenv("DB_NAME")

DATABASE_URL = f"mysql+pymysql://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
engine = create_engine(DATABASE_URL)


def normalizar_ais(valor):
    if pd.isna(valor):
        return None

    texto = str(valor).upper()
    numeros = re.findall(r'\d+', texto)

    if numeros:
        return int(numeros[0])

    return None


def normalizar_municipio(valor):
    return str(valor).strip().upper()


def extrair_ano(data):
    return pd.to_datetime(data, errors="coerce").dt.year



def ler_dados():
    cvli = pd.read_excel("data/cvli.xlsx")
    armas = pd.read_excel("data/armas.xlsx")
    furtos = pd.read_excel("data/furtos.xlsx")

    return cvli, armas, furtos



def transformar(cvli, armas, furtos):
    cvli.columns = cvli.columns.str.lower()
    armas.columns = armas.columns.str.lower()
    furtos.columns = furtos.columns.str.lower()


    cvli["ais"] = cvli["ais"].apply(normalizar_ais)
    armas["ais"] = armas["ais"].apply(normalizar_ais)
    furtos["ais"] = furtos["ais"].apply(normalizar_ais)

    
    cvli = cvli.dropna(subset=["ais"])
    armas = armas.dropna(subset=["ais"])
    furtos = furtos.dropna(subset=["ais"])

    
    cvli = cvli[cvli["município"].apply(normalizar_municipio) == "FORTALEZA"].copy()
    armas = armas[armas["município"].apply(normalizar_municipio) == "FORTALEZA"].copy()
    furtos = furtos[furtos["município"].apply(normalizar_municipio) == "FORTALEZA"].copy()

   
    cvli["ano"] = extrair_ano(cvli["data"])
    armas["ano"] = extrair_ano(armas["data"])
    furtos["ano"] = extrair_ano(furtos["data"])

    
    cvli_ano = cvli.groupby(["ais", "ano"]).size().reset_index(name="total_cvli")
    armas_ano = armas.groupby(["ais", "ano"])["quantidade"].sum().reset_index(name="total_armas")
    furtos_ano = furtos.groupby(["ais", "ano"]).size().reset_index(name="total_furtos")

    
    base = cvli_ano.merge(armas_ano, on=["ais", "ano"], how="outer")
    base = base.merge(furtos_ano, on=["ais", "ano"], how="outer")

    
    base[["total_cvli", "total_armas", "total_furtos"]] = \
        base[["total_cvli", "total_armas", "total_furtos"]].fillna(0)

    return base

def calcular_medianas(base):

    medianas = base.groupby("ais").agg(
        cvli_mediana=("total_cvli", "median"),
        armas_mediana=("total_armas", "median"),
        furto_mediana=("total_furtos", "median")
    ).reset_index()

    medianas["periodo_inicio"] = 2009
    medianas["periodo_fim"] = 2025
    medianas["updated_at"] = datetime.now()

    return medianas



def salvar_mysql(df):

    with engine.begin() as connection:
        for _, row in df.iterrows():

            query = text("""
                INSERT INTO ais_statistics
                (ais, cvli_mediana, armas_mediana, furto_mediana,
                 periodo_inicio, periodo_fim, updated_at)
                VALUES
                (:ais, :cvli_mediana, :armas_mediana, :furto_mediana,
                 :periodo_inicio, :periodo_fim, :updated_at)
                ON DUPLICATE KEY UPDATE
                    cvli_mediana = VALUES(cvli_mediana),
                    armas_mediana = VALUES(armas_mediana),
                    furto_mediana = VALUES(furto_mediana),
                    periodo_inicio = VALUES(periodo_inicio),
                    periodo_fim = VALUES(periodo_fim),
                    updated_at = VALUES(updated_at);
            """)

            connection.execute(query, {
                "ais": int(row["ais"]),
                "cvli_mediana": float(row["cvli_mediana"]),
                "armas_mediana": float(row["armas_mediana"]),
                "furto_mediana": float(row["furto_mediana"]),
                "periodo_inicio": int(row["periodo_inicio"]),
                "periodo_fim": int(row["periodo_fim"]),
                "updated_at": row["updated_at"]
            })


def main():
    cvli, armas, furtos = ler_dados()
    base = transformar(cvli, armas, furtos)
    medianas = calcular_medianas(base)
    salvar_mysql(medianas)


if __name__ == "__main__":
    main()
