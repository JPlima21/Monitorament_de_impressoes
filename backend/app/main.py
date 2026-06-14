import hmac
import os
from pathlib import Path

from flask import Flask, Response, request

from config import (
    HISTORICO_FECHAMENTO_DIARIO,
    MONITOR_INTERVAL_SECONDS,
)
from routes.api import create_api_blueprint
from routes.web import create_web_blueprint
from services.historico_service import inicializar_banco
from services.monitor_service import PrinterMonitorService
from services.printer_config_service import PrinterConfigService


PROJECT_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIR = PROJECT_ROOT / "frontend"


def _auth_configurada():
    return bool(os.getenv("APP_AUTH_USER") and os.getenv("APP_AUTH_PASSWORD"))


def _resposta_auth_requerida():
    return Response(
        "Autenticacao requerida.",
        401,
        {"WWW-Authenticate": 'Basic realm="Monitor de Impressoras"'},
    )


def _registrar_autenticacao_basica(app):
    @app.before_request
    def exigir_autenticacao_basica():
        if request.endpoint == "static" or not _auth_configurada():
            return None

        auth = request.authorization
        usuario = os.getenv("APP_AUTH_USER")
        senha = os.getenv("APP_AUTH_PASSWORD")

        usuario_ok = auth and hmac.compare_digest(auth.username or "", usuario)
        senha_ok = auth and hmac.compare_digest(auth.password or "", senha)

        if not usuario_ok or not senha_ok:
            return _resposta_auth_requerida()

        return None


# Monta a aplicação Flask, inicializa o banco, carrega impressoras e inicia o monitoramento
def create_app():
    app = Flask(
        __name__,
        template_folder=str(FRONTEND_DIR / "templates"),
        static_folder=str(FRONTEND_DIR / "static"),
        static_url_path="/static",
    )
    _registrar_autenticacao_basica(app)
    armazenamento_mariadb = None
    inicializar_banco(armazenamento_mariadb)
    printer_config_service = PrinterConfigService(armazenamento_mariadb)
    printer_configs = printer_config_service.list_configs()

    monitor_service = PrinterMonitorService(
        printer_configs=printer_configs,
        historico_storage=armazenamento_mariadb,
        monitor_interval=MONITOR_INTERVAL_SECONDS,
        daily_close_time=HISTORICO_FECHAMENTO_DIARIO,
    )
    monitor_service.start()

    app.register_blueprint(create_api_blueprint(monitor_service, printer_config_service))
    app.register_blueprint(create_web_blueprint())

    return app


app = create_app()


if __name__ == "__main__":
    debug_mode = os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(debug=debug_mode)
