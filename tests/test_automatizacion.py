"""Pruebas de la fase 4: escritura segura, candado, reintentos, respaldo, auditoría y orquestador.
Incluye fallas simuladas (corte a mitad de escritura, servidor que falla, candado huérfano)."""
import json
import os
import sys
import threading
import zipfile
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import pandas as pd
import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import almacen  # noqa: E402
import auditoria_integridad as aud  # noqa: E402
import automatizacion  # noqa: E402
import red  # noqa: E402
import respaldo  # noqa: E402


# ---------------------------------------------------------------- almacen
def _pred(ids, gen, extra=False):
    d = pd.DataFrame({'p_local': 0.5, 'p_empate': 0.3, 'p_visita': 0.2, 'generado': gen}, index=pd.Index(ids, name='event_id'))
    if extra:
        d.insert(3, 'p_nuevo', 0.4)
    return d


def test_escritura_atomica_conserva_el_anterior_si_falla(tmp_path):
    ruta = tmp_path / 'a.csv'
    ruta.write_text('original\n')

    def falla(tmp):
        open(tmp, 'w').write('a medias')
        raise RuntimeError('apagón simulado')
    with pytest.raises(RuntimeError):
        almacen.escribir_atomico(falla, str(ruta))
    assert ruta.read_text() == 'original\n'
    assert os.listdir(tmp_path) == ['a.csv']           # no deja temporales


def test_historial_solo_crece(tmp_path):
    ruta = str(tmp_path / 'h.csv')
    almacen.agregar_historial(_pred(['1', '2'], 'g1'), ruta)
    almacen.agregar_historial(_pred(['1', '3'], 'g2'), ruta)
    h = pd.read_csv(ruta, dtype={'event_id': str})
    assert len(h) == 4 and list(h['generado']) == ['g1', 'g1', 'g2', 'g2']


def test_historial_sin_salto_final_no_pega_filas(tmp_path):
    ruta = tmp_path / 'h.csv'
    almacen.agregar_historial(_pred(['1'], 'g1'), str(ruta))
    ruta.write_text(ruta.read_text().rstrip('\n'))     # archivo editado a mano sin salto final
    almacen.agregar_historial(_pred(['2'], 'g2'), str(ruta))
    assert len(pd.read_csv(ruta)) == 2


def test_historial_columnas_nuevas_respalda_y_no_pierde_filas(tmp_path):
    ruta = str(tmp_path / 'h.csv')
    almacen.agregar_historial(_pred(['1', '2'], 'g1'), ruta)
    almacen.agregar_historial(_pred(['3'], 'g2', extra=True), ruta, carpeta_respaldo=str(tmp_path / 'resp'))
    h = pd.read_csv(ruta, dtype={'event_id': str})
    assert len(h) == 3 and 'p_nuevo' in h and h['p_nuevo'].isna().sum() == 2
    copias = os.listdir(tmp_path / 'resp')
    assert len(copias) == 1 and len(pd.read_csv(tmp_path / 'resp' / copias[0])) == 2


def test_ruta_libre_no_pisa(tmp_path):
    a = tmp_path / 'pred_x.csv'
    assert almacen.ruta_libre(str(a)) == str(a)
    a.write_text('x')
    assert almacen.ruta_libre(str(a)).endswith('pred_x_2.csv')


# ---------------------------------------------------------------- candado (correr.py)
@pytest.fixture
def correr_mod(tmp_path, monkeypatch):
    monkeypatch.chdir(RAIZ)
    import importlib
    import correr
    importlib.reload(correr)
    monkeypatch.chdir(tmp_path)
    return correr


def test_candado_impide_dos_corridas(correr_mod, tmp_path):
    c = str(tmp_path / 'lock')
    assert correr_mod.tomar_candado(c)
    assert not correr_mod.tomar_candado(c)             # mientras la primera sigue, la segunda se salta
    correr_mod.soltar_candado(c)
    assert not os.path.exists(c)
    assert correr_mod.tomar_candado(c)


def test_candado_huerfano_vencido_se_recupera(correr_mod, tmp_path, monkeypatch):
    c = str(tmp_path / 'lock')
    viejo = (datetime.now() - timedelta(hours=5)).isoformat(timespec='seconds')
    json.dump({'pid': 999999, 'inicio': viejo}, open(c, 'w'))
    monkeypatch.setattr(correr_mod, '_proceso_vivo', lambda pid: None)   # sin psutil: decide la edad
    assert correr_mod.tomar_candado(c)


def test_candado_de_proceso_muerto_se_recupera(correr_mod, tmp_path, monkeypatch):
    c = str(tmp_path / 'lock')
    json.dump({'pid': 999999, 'inicio': datetime.now().isoformat(timespec='seconds')}, open(c, 'w'))
    monkeypatch.setattr(correr_mod, '_proceso_vivo', lambda pid: False)
    assert correr_mod.tomar_candado(c)


def test_candado_ilegible_se_recupera(correr_mod, tmp_path):
    c = tmp_path / 'lock'
    c.write_text('basura')
    assert correr_mod.tomar_candado(str(c))


def test_soltar_no_borra_candado_ajeno(correr_mod, tmp_path):
    c = str(tmp_path / 'lock')
    json.dump({'pid': os.getpid() + 1, 'inicio': datetime.now().isoformat()}, open(c, 'w'))
    correr_mod.soltar_candado(c)
    assert os.path.exists(c)


# ---------------------------------------------------------------- reintentos (red.py)
class _Inestable(BaseHTTPRequestHandler):
    fallos = 2
    vistos = 0

    def do_GET(self):
        type(self).vistos += 1
        if type(self).vistos <= type(self).fallos:
            self.send_response(503); self.send_header('Retry-After', '0'); self.end_headers(); return
        self.send_response(200); self.end_headers(); self.wfile.write(b'a,b\n1,2\n')

    def log_message(self, *a):
        pass


def test_reintenta_si_el_servidor_falla():
    _Inestable.vistos = 0
    srv = HTTPServer(('127.0.0.1', 0), _Inestable)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        red.activar_reintentos()
        df = red.leer_csv(f'http://127.0.0.1:{srv.server_port}/x.csv')
        assert list(df.columns) == ['a', 'b'] and _Inestable.vistos == 3
    finally:
        srv.shutdown()


# ---------------------------------------------------------------- respaldo
def _proyecto(tmp_path):
    for c in ('datos', 'predicciones', 'modelos', 'datos/espn_raw'):
        (tmp_path / c).mkdir(parents=True, exist_ok=True)
    (tmp_path / 'datos' / 'a.csv').write_text('x\n1\n')
    (tmp_path / 'datos' / 'espn_raw' / 'cache.json').write_text('{}')
    (tmp_path / 'predicciones' / 'historial_predicciones.csv').write_text('event_id\n1\n')
    (tmp_path / 'modelos' / 'config.json').write_text('{}')
    return tmp_path


def test_respaldo_crea_verifica_y_restaura(tmp_path):
    p = _proyecto(tmp_path)
    ruta, n, _ = respaldo.crear(str(p), ahora=datetime(2026, 12, 16, 23, 40))
    nombres = zipfile.ZipFile(ruta).namelist()
    assert n == 3 and 'datos/a.csv' in nombres and not any('espn_raw' in x for x in nombres)
    (p / 'datos' / 'a.csv').write_text('dañado')
    respaldo.restaurar(str(p), os.path.basename(ruta))
    assert (p / 'datos' / 'a.csv').read_text() == 'x\n1\n'
    assert any(f.startswith('antes_de_restaurar_') for f in os.listdir(p / 'respaldos'))


def test_rotacion_conserva_14_dias_y_8_semanas(tmp_path):
    d = tmp_path / 'respaldos'; d.mkdir()
    inicio = datetime(2026, 12, 16, 23, 40)
    for i in range(120):
        (d / f'respaldo_{inicio - timedelta(days=i):%Y-%m-%d_%H%M}.zip').write_text('z')
    (d / f'respaldo_{inicio:%Y-%m-%d}_0300.zip').write_text('z')      # dos el mismo día
    respaldo.rotar(str(tmp_path))
    quedan = sorted(os.listdir(d))
    assert len(quedan) == 14 + 8
    assert f'respaldo_{inicio:%Y-%m-%d_%H%M}.zip' in quedan and f'respaldo_{inicio:%Y-%m-%d}_0300.zip' not in quedan


# ---------------------------------------------------------------- auditoría
def _proyecto_auditable(tmp_path, n=1200):
    d = tmp_path / 'datos'; d.mkdir()
    base = pd.DataFrame({'event_id': range(n), 'goles_local': 1, 'goles_visita': 0})
    for f in ('partidos_cuotas.csv', 'espn_partidos.csv', 'espn_equipos.csv'):
        base.to_csv(d / f, index=False)
    base.to_csv(d / 'variables_eventos.csv.gz', index=False)
    (tmp_path / 'modelos').mkdir()
    json.dump({'lineas': {'goles': [2.5]}}, open(tmp_path / 'modelos' / 'config.json', 'w'))
    for s in ('', '_total'):
        (tmp_path / 'modelos' / f'xgb_goles{s}.json').write_text('{}')
    pd.DataFrame({'final_p_goles_mas_2.5': [0.5]}).to_csv(tmp_path / 'modelos' / 'backtest_eventos.csv', index=False)
    (tmp_path / 'predicciones').mkdir()
    return tmp_path


def test_auditoria_ok_y_detecta_perdida_de_filas(tmp_path):
    p = _proyecto_auditable(tmp_path)
    assert aud.Auditoria(str(p)).correr(datetime(2026, 12, 16, 23, 40))['estado'] != aud.GRAVE
    pd.DataFrame({'event_id': range(1100), 'goles_local': 1, 'goles_visita': 0}).to_csv(p / 'datos' / 'espn_partidos.csv', index=False)
    inf = aud.Auditoria(str(p)).correr(datetime(2026, 12, 16, 23, 50))
    assert inf['estado'] == aud.GRAVE and any('perdió filas' in i['detalle'] for i in inf['items'])


def test_auditoria_detecta_probabilidades_imposibles(tmp_path):
    p = _proyecto_auditable(tmp_path)
    pd.DataFrame({'event_id': ['1', '1'], 'fecha_utc': '2026-12-20T15:00Z', 'generado': '2026-12-16_0800',
                  'p_local': [0.5, 1.4], 'p_empate': 0.3, 'p_visita': 0.2}).to_csv(p / 'predicciones' / 'historial_predicciones.csv', index=False)
    inf = aud.Auditoria(str(p)).correr(datetime(2026, 12, 16, 23, 40))
    detalles = ' '.join(i['detalle'] for i in inf['items'])
    assert inf['estado'] == aud.GRAVE and 'fuera de 0–100' in detalles and 'repetidas' in detalles


def test_auditoria_modelo_incompleto(tmp_path):
    p = _proyecto_auditable(tmp_path)
    os.remove(p / 'modelos' / 'xgb_goles_total.json')
    inf = aud.Auditoria(str(p)).correr()
    assert any(i['tema'] == 'modelo activo' and i['nivel'] == aud.GRAVE for i in inf['items'])


# ---------------------------------------------------------------- orquestador
@pytest.mark.parametrize('codigos,esperado', [((0, 0), 'ok'), ((3,), 'saltada'), ((0, 1), 'error'), ((1, 0), 'error')])
def test_orquestador_registra_estado(tmp_path, monkeypatch, codigos, esperado):
    monkeypatch.setattr(automatizacion, 'REGISTRO', str(tmp_path / 'auto.csv'))
    seq = iter(codigos)
    monkeypatch.setattr(automatizacion, '_correr', lambda cmd, env=None: (next(seq), 'fin'))
    tarea = 'cierre' if len(codigos) == 2 else 'prediccion'
    rc = automatizacion.ejecutar(tarea)
    fila = pd.read_csv(tmp_path / 'auto.csv').iloc[-1]
    assert fila['estado'] == esperado and fila['tarea'] == tarea and rc == (1 if esperado == 'error' else 0)

