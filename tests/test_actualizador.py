"""Pruebas del actualizador (fase 6): trae solo código, nunca toca datos, respalda y revierte."""
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import actualizador as A  # noqa: E402

pytestmark = pytest.mark.skipif(not A.hay_git(), reason='git no está instalado')


def _git(cwd, *args):
    subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *args], cwd=cwd, check=True, capture_output=True)


def _escribir(base, archivos):
    for ruta, txt in archivos.items():
        p = os.path.join(base, ruta)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf-8', newline='') as f:   # sin \r\n en Windows: el contenido debe ser exacto
            f.write(txt)


@pytest.fixture
def escenario(tmp_path):
    origen, proy = tmp_path / 'origen', tmp_path / 'proyecto'
    origen.mkdir(); proy.mkdir()
    v1 = {'app.py': 'v1\n', 'util.py': 'u1\n', 'viejo.py': 'x\n', 'datos/partidos.csv': 'a\n1\n', 'modelos/config.json': '{}'}
    _escribir(origen, v1)
    _git(origen, 'init', '-q', '-b', 'main'); _git(origen, 'add', '-A'); _git(origen, 'commit', '-qm', 'v1')
    _escribir(proy, v1)
    _escribir(proy, {'datos/partidos.csv': 'a\n1\n2\n3\n'})        # los datos locales ya avanzaron
    return str(origen), str(proy)


def test_primera_vez_al_dia_y_luego_solo_codigo(escenario):
    origen, proy = escenario
    espejo = A.preparar_espejo(proy, url=origen)
    plan = A.planear(proy, espejo)
    assert plan['al_dia'] and plan['actual'] is None
    A.guardar_estado(proy, {'commit': plan['nuevo']})

    _escribir(origen, {'app.py': 'v2\n', 'nuevo.py': 'n\n', 'datos/partidos.csv': 'a\n9\n', 'modelos/config.json': '{"x": 1}'})
    os.remove(os.path.join(origen, 'viejo.py'))
    _git(origen, 'add', '-A'); _git(origen, 'commit', '-qm', 'v2')
    A.preparar_espejo(proy, url=origen)
    plan = A.planear(proy, espejo)
    assert plan['actualizados'] == ['app.py'] and plan['nuevos'] == ['nuevo.py']
    assert plan['eliminados_en_github'] == ['viejo.py'] and not plan['cambios_locales']

    zip_ruta = A.aplicar(proy, espejo, plan)
    leer = lambda r: open(os.path.join(proy, r), encoding='utf-8').read()
    assert leer('app.py') == 'v2\n' and leer('nuevo.py') == 'n\n'
    assert leer('datos/partidos.csv') == 'a\n1\n2\n3\n' and leer('modelos/config.json') == '{}'   # datos intactos
    assert os.path.exists(os.path.join(proy, 'viejo.py'))                                            # no se borra nada
    assert os.path.exists(zip_ruta) and A.leer_estado(proy)['commit'] == plan['nuevo']
    assert A.planear(proy, espejo)['al_dia']

    r = A.revertir(proy)
    assert leer('app.py') == 'v1\n' and not os.path.exists(os.path.join(proy, 'nuevo.py'))
    assert r['apartados'] == ['nuevo.py'] and os.path.exists(os.path.join(proy, 'respaldos', 'apartados_al_revertir', 'nuevo.py'))
    assert A.leer_estado(proy)['commit'] != plan['nuevo']


def test_detecta_cambio_local(escenario):
    origen, proy = escenario
    espejo = A.preparar_espejo(proy, url=origen)
    A.guardar_estado(proy, {'commit': A.planear(proy, espejo)['nuevo']})
    _escribir(proy, {'util.py': 'cambio hecho a mano\n'})
    _escribir(origen, {'util.py': 'u2\n'}); _git(origen, 'commit', '-qam', 'v2')
    A.preparar_espejo(proy, url=origen)
    plan = A.planear(proy, espejo)
    assert plan['cambios_locales'] == ['util.py']
    zip_ruta = A.aplicar(proy, espejo, plan)
    import zipfile
    assert zipfile.ZipFile(zip_ruta).read('util.py') == b'cambio hecho a mano\n'   # el cambio local queda guardado


def test_finales_de_linea_no_cuentan_como_cambio(escenario):
    origen, proy = escenario
    open(os.path.join(proy, 'app.py'), 'wb').write(b'v1\r\n')
    plan = A.planear(proy, A.preparar_espejo(proy, url=origen))
    assert plan['al_dia']


def test_rutas_protegidas():
    for r in ('datos/x.csv', 'predicciones/historial_predicciones.csv', 'modelos/config.json', 'respaldos/a.zip',
              'logs/x.txt', '.venv/x', 'version_instalada.json', '.env'):
        assert A.protegido(r)
    for r in ('app.py', 'pages/00_Centro_de_control.py', 'requirements.txt', 'docs/MANUAL.md'):
        assert not A.protegido(r)


def test_revertir_sin_respaldos(tmp_path):
    with pytest.raises(FileNotFoundError):
        A.revertir(str(tmp_path))


def test_comando_unico_ayuda(capsys):
    import modelo
    assert modelo.main(['ayuda']) == 0
    assert 'actualizar' in capsys.readouterr().out
    assert modelo.main(['no-existe']) == 2
