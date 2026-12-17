"""Revisa la sintaxis de todos los .py y de las celdas de código de los cuadernos .ipynb.

No ejecuta nada ni necesita datos ni internet: solo compila. Lo usa GitHub Actions y se puede
correr en el PC:
    python scripts/verificar_sintaxis.py
"""
import ast
import json
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[1]
EXCLUIR = {'.venv', 'venv', '.venv_v2', '.git', 'research_local', '__pycache__', 'datos', 'modelos',
           'modelos_candidato', 'modelos_versiones', 'predicciones', 'logs'}


def archivos(patron):
    for p in sorted(RAIZ.rglob(patron)):
        if not EXCLUIR.intersection(p.relative_to(RAIZ).parts):
            yield p


def codigo_celdas(ruta):
    nb = json.loads(ruta.read_text(encoding='utf-8'))
    for i, c in enumerate(nb.get('cells', []), 1):
        if c.get('cell_type') != 'code':
            continue
        s = c['source']
        s = ''.join(s) if isinstance(s, list) else s
        # Igual que correr.py: las líneas mágicas (% y !) no son Python
        yield i, '\n'.join(l for l in s.splitlines() if not l.strip().startswith(('%', '!')))


def main():
    errores, n_py, n_celdas = [], 0, 0
    for p in archivos('*.py'):
        n_py += 1
        try:
            ast.parse(p.read_text(encoding='utf-8'), filename=str(p))
        except SyntaxError as e:
            errores.append(f'{p.relative_to(RAIZ)}:{e.lineno}: {e.msg}')
    for p in archivos('*.ipynb'):
        try:
            for i, src in codigo_celdas(p):
                n_celdas += 1
                try:
                    ast.parse(src, filename=f'{p.name} celda {i}')
                except SyntaxError as e:
                    errores.append(f'{p.relative_to(RAIZ)} celda {i}, línea {e.lineno}: {e.msg}')
        except (json.JSONDecodeError, KeyError) as e:
            errores.append(f'{p.relative_to(RAIZ)}: cuaderno inválido ({e})')
    print(f'Revisados {n_py} archivos .py y {n_celdas} celdas de cuadernos.')
    for e in errores:
        print('ERROR', e)
    return 1 if errores else 0


if __name__ == '__main__':
    sys.exit(main())
