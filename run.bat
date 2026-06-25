@echo off
title Treinador de TCC - Inicializador
cd /d "%~dp0"

if not exist .venv (
    echo Ambiente virtual venv nao encontrado.
    echo Criando ambiente virtual...
    python -m venv .venv
    if errorlevel 1 (
        echo Falha ao criar o ambiente virtual. Certifique-se de que o Python esta instalado e no PATH.
        pause
        exit /b 1
    )
    
    echo Instalando dependencias de requirements.txt...
    .venv\Scripts\pip.exe install -r requirements.txt
    if errorlevel 1 (
        echo Falha ao instalar as dependencias. Verifique sua conexao de internet.
        pause
        exit /b 1
    )
)

echo Iniciando o Servidor e HUD do Treinador de TCC...
.venv\Scripts\python.exe -m src.server
if errorlevel 2 (
    echo O aplicativo encerrou com um erro inesperado.
    pause
)
