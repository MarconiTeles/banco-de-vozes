"""`drama-voice narrar` / `banco_vozes.py run narrar` vão SÓ para a Segmind (Marconi, 02/12/2026; aplicado em 07/12/2026).
Só valem as 12 vozes de integrations/segmind.json; voz fora dá erro claro (código 4) sem clonar e sem Drama; o Drama não é
fallback nem reserva (reserva recusada com código 2): se a Segmind falhar, a reserva é o Higgsfield (Marconi, 07/12/2026 06:33)."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import banco_vozes as b

DOZE = {'alexandre', 'fernando', 'fernando-augusto', 'felipe-ladeira', 'marcio', 'manu',
        'ester', 'tio-phill', 'house', 'tony-stark', 'tony-garrido', 'voldemort'}


class NarrarSoSegmind(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(); self.addCleanup(self.d.cleanup)
        self.chamadas = []
        p = patch.object(b, 'executar_runtime', lambda cmd: self.chamadas.append(cmd) or 0); p.start(); self.addCleanup(p.stop)
        p = patch.object(b, 'segmind_voz_cmd', lambda: ['node', '/orq/segmind-voz.mjs']); p.start(); self.addCleanup(p.stop)
        p = patch.dict(os.environ, {}, clear=False); p.start(); self.addCleanup(p.stop)
        os.environ.pop('SEGMIND_VOZ_RESERVA', None)

    def roteiro(self, voz):
        f = Path(self.d.name) / f'{voz}.json'
        f.write_text(json.dumps({'schema': 'drama-narracao/1', 'voz': voz, 'partes': [{'id': 'body', 'texto': 'Oi.'}]}))
        return str(f)

    def test_tabela_tem_as_12_vozes(self):
        self.assertEqual({v['voz'] for v in b.vozes_segmind()}, DOZE)
        for v in b.vozes_segmind():
            self.assertTrue(v.get('voice_id'), v['voz'])

    def test_voz_da_tabela_vai_para_segmind_voz_narrar(self):
        for voz in ('fernando-v1', 'tony-stark', 'alexandre-comfort-f71162ed-v2', 'manu-indignada-v2'):
            rot = self.roteiro(voz)
            self.assertEqual(b.narrar_segmind(['--roteiro', rot, '--saida', '/tmp/x']), 0)
            cmd = self.chamadas[-1]
            self.assertEqual(cmd[:3], ['node', '/orq/segmind-voz.mjs', 'narrar'])
            self.assertEqual(cmd[-2:], ['--motor', 'segmind'])
            self.assertEqual(cmd.count('--motor'), 1)
            self.assertIn(rot, cmd)

    def test_motor_auto_vira_segmind(self):
        rot = self.roteiro('house-v1')
        self.assertEqual(b.narrar_segmind(['--roteiro', rot, '--motor', 'auto']), 0)
        self.assertEqual(self.chamadas[-1].count('--motor'), 1)
        self.assertEqual(self.chamadas[-1][-1], 'segmind')

    def test_voz_fora_da_tabela_erro_claro_sem_drama(self):
        for voz in ('airton-v1', 'marconi-v1', 'narrador-x', ''):
            rot = self.roteiro(voz or 'vazia')
            if not voz:
                Path(rot).write_text(json.dumps({'schema': 'drama-narracao/1', 'partes': []}))
            self.assertEqual(b.narrar_segmind(['--roteiro', rot]), 4)
        self.assertEqual(self.chamadas, [])

    def test_drama_como_reserva_ou_motor_drama_recusa_2(self):
        rot = self.roteiro('fernando-v1')
        self.assertEqual(b.narrar_segmind(['--roteiro', rot, '--motor', 'drama']), 2)
        self.assertEqual(b.narrar_segmind(['--roteiro', rot, '--motor=drama']), 2)
        os.environ['SEGMIND_VOZ_RESERVA'] = '1'
        self.assertEqual(b.narrar_segmind(['--roteiro', rot]), 2)
        self.assertEqual(self.chamadas, [])

    def test_sem_roteiro_codigo_2(self):
        self.assertEqual(b.narrar_segmind([]), 2)


class SegmindVozCmd(unittest.TestCase):
    def test_caminho_por_variavel(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'segmind-voz.mjs'; f.write_text('// x')
            with patch.dict(os.environ, {'ULTRON_SEGMIND_VOZ': str(f)}), patch.object(b.shutil, 'which', lambda n: '/usr/bin/node' if n == 'node' else None):
                self.assertEqual(b.segmind_voz_cmd(), ['/usr/bin/node', str(f)])

    def test_sem_segmind_voz_erro_sem_drama(self):
        with patch.dict(os.environ, {'ULTRON_SEGMIND_VOZ': '/nao/existe.mjs'}), patch.object(b.shutil, 'which', lambda n: None), \
                patch.object(b.Path, 'home', lambda: Path('/nao/existe')):
            with self.assertRaises(RuntimeError) as cm:
                b.segmind_voz_cmd()
            self.assertIn('Drama nao entra', str(cm.exception))


class LancadorRecusaReserva(unittest.TestCase):
    def test_lancador_drama_voice_recusa_reserva_com_2(self):
        aqui = Path(b.__file__).resolve().parent
        r = subprocess.run([sys.executable, str(aqui / 'drama-voice'), 'narrar', '--roteiro', 'x.json'], capture_output=True, text=True,
                           timeout=60, env={**os.environ, 'SEGMIND_VOZ_RESERVA': '1'})
        self.assertEqual(r.returncode, 2, r.stderr[-400:])
        err = json.loads(r.stderr.strip().splitlines()[-1])['error']
        self.assertIn('nao e fallback nem reserva', err)
        self.assertIn('Higgsfield', err)


if __name__ == '__main__':
    unittest.main()
