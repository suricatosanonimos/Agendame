import os
from pathlib import Path
from fastapi.templating import Jinja2Templates


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
template_dir = os.path.join(BASE_DIR, 'app', 'templates')
#templates = Jinja2Templates(directory=template_dir)

print(template_dir)
print(template_dir)
print(template_dir)
print(template_dir)
print()

# ======================================================
class TemplatesConfig:
    """Configuração dos templates Jinja2 para FastAPI."""

    def __init__(self):
        # BASE_DIR é o diretório do projeto (Agendame/)
        self.BASE_DIR = os.path.dirname(
            os.path.dirname(os.path.abspath(__file__))
        )
        print(f'BASE_DIR: {self.BASE_DIR}')
        # Diretório de templates (dentro de app/)
        self.template_dir = f'{self.BASE_DIR}/app/templates'
        self.templates = Jinja2Templates(directory=str(self.template_dir))
        # Diretório de arquivos estáticos (dentro de app/)
        self.static_dir = f'{self.BASE_DIR}/static'
        # Verificar se o diretório static existe
        if not os.path.exists(self.static_dir):
            print(f'Aviso: Diretório static não encontrado: {self.static_dir}')
            # Criar o diretório se não existir
            #os.mkdir(path=self.static_dir)
            #print(f'Diretório static criado: {self.static_dir}')


########################################################################
templates_config = TemplatesConfig()
templates = templates_config.templates