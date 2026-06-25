import os
import sys

def convert_to_pdf(input_path: str) -> str:
    """
    Converte um arquivo PPT/PPTX para PDF usando a API COM do Microsoft PowerPoint no Windows.
    Retorna o caminho absoluto para o PDF gerado. Utiliza cache baseado na data de modificação.
    """
    if sys.platform != "win32":
        raise NotImplementedError("A conversão automática de PPTX requer ambiente Windows.")

    try:
        import win32com.client
    except ImportError:
        raise ImportError("pywin32 não está instalado.")

    abs_input = os.path.abspath(input_path)
    if not os.path.isfile(abs_input):
        raise FileNotFoundError(f"Arquivo não encontrado: {abs_input}")

    base, ext = os.path.splitext(abs_input)
    if ext.lower() not in [".ppt", ".pptx"]:
        # Se já for PDF, apenas retorna
        return abs_input

    pdf_path = base + ".pdf"

    # Estratégia de Cache: Se o PDF já existir e for mais recente que o PPTX, usamos ele.
    if os.path.exists(pdf_path):
        if os.path.getmtime(pdf_path) >= os.path.getmtime(abs_input):
            print(f"[PPTX Converter] Usando versão em cache: {pdf_path}")
            return pdf_path

    print(f"[PPTX Converter] Convertendo {abs_input} para PDF via PowerPoint...")
    powerpoint = None
    deck = None
    try:
        # DispatchEx tenta criar uma nova instância isolada
        powerpoint = win32com.client.DispatchEx("Powerpoint.Application")
        # No PowerPoint, DisplayAlerts usa enums específicos, mas False costuma mapear bem.
        # Em algumas versões requer powerpoint.DisplayAlerts = 1 (ppAlertsNone)
        
        # O parâmetro WithWindow=False garante que não pisque uma janela
        deck = powerpoint.Presentations.Open(abs_input, WithWindow=False)
        
        # 32 é o valor da enumeração ppSaveAsPDF
        deck.SaveAs(pdf_path, 32)
        deck.Close()
        print(f"[PPTX Converter] Conversão concluída com sucesso: {pdf_path}")
    except Exception as e:
        raise RuntimeError(f"Erro ao comunicar com o PowerPoint nativo. Certifique-se de que o Microsoft Office está instalado. Detalhes: {e}")
    finally:
        try:
            if powerpoint is not None:
                # Quit fecha a instância que criamos com DispatchEx
                powerpoint.Quit()
        except:
            pass

    return pdf_path
