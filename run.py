import os
import sys
import subprocess

def main():
    # Base directory of this script
    base_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(base_dir)

    # Paths to venv and pip
    venv_dir = os.path.join(base_dir, ".venv")
    if sys.platform == "win32":
        venv_python = os.path.join(venv_dir, "Scripts", "python.exe")
        venv_pip = os.path.join(venv_dir, "Scripts", "pip.exe")
    else:
        venv_python = os.path.join(venv_dir, "bin", "python")
        venv_pip = os.path.join(venv_dir, "bin", "pip")

    # If venv doesn't exist, create it and install requirements
    if not os.path.exists(venv_dir):
        print("Ambiente virtual (.venv) não encontrado.")
        print("Criando ambiente virtual...")
        try:
            subprocess.run([sys.executable, "-m", "venv", ".venv"], check=True)
        except Exception as e:
            print(f"Erro ao criar venv: {e}")
            sys.exit(1)

        print("Instalando dependências de requirements.txt...")
        try:
            subprocess.run([venv_pip, "install", "-r", "requirements.txt"], check=True)
        except Exception as e:
            print(f"Erro ao instalar dependências: {e}")
            sys.exit(1)

    # If we are not currently running under the venv interpreter, re-run with it
    if sys.executable != os.path.abspath(venv_python):
        print("Alternando execução para o interpretador do ambiente virtual...")
        try:
            # Pass all arguments to the venv python
            res = subprocess.run([venv_python, __file__] + sys.argv[1:])
            sys.exit(res.returncode)
        except Exception as e:
            print(f"Erro ao iniciar interpretador virtual: {e}")
            sys.exit(1)

    # Inside venv now: execute the server
    print("Iniciando o Treinador de TCC...")
    try:
        res = subprocess.run([sys.executable, "-m", "src.server"])
        sys.exit(res.returncode)
    except Exception as e:
        print(f"Erro ao iniciar o servidor: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
