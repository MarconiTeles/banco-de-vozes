"""`drama-voice narrar` / `banco_vozes.py run narrar` vão à Segmind, padrão (Marconi, 02/12/2026). Só valem as 12 vozes de
integrations/segmind.json; voz fora dá erro claro (código 4) sem clonar e sem Drama. Drama 3 local como RESERVA (Marconi,
07/12/2026 06:20: "Nao, o Drama fica como reserva se a Segmind falhar"): com SEGMIND_VOZ_RESERVA=1 e o motivo em
DRAMA_RESERVA_MOTIVO o lançador passa o narrar ao runtime do Drama; reserva sem motivo e --motor drama recusam (código 2)."""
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
        os.environ.pop('DRAMA_RESERVA_MOTIVO', None)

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

    def test_motivo_reserva(self):
        self.assertIsNone(b.motivo_reserva())
        os.environ['SEGMIND_VOZ_RESERVA'] = '1'
        self.assertIsNone(b.motivo_reserva())
        os.environ['DRAMA_RESERVA_MOTIVO'] = '  sem crédito:  saldo 0 '
        self.assertEqual(b.motivo_reserva(), 'sem crédito: saldo 0')
        os.environ['SEGMIND_VOZ_RESERVA'] = '0'
        self.assertIsNone(b.motivo_reserva())

    def test_drama_como_primeira_opcao_ou_reserva_sem_volta_a_segmind_recusa_2(self):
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
            self.assertIn('Drama so entra como reserva', str(cm.exception))


class LancadorReserva(unittest.TestCase):
    def test_lancador_drama_voice_recusa_reserva_sem_motivo_com_2(self):
        aqui = Path(b.__file__).resolve().parent
        env = {**os.environ, 'SEGMIND_VOZ_RESERVA': '1'}; env.pop('DRAMA_RESERVA_MOTIVO', None)
        r = subprocess.run([sys.executable, str(aqui / 'drama-voice'), 'narrar', '--roteiro', 'x.json'], capture_output=True, text=True,
                           timeout=60, env=env, encoding='utf-8')
        self.assertEqual(r.returncode, 2, r.stderr[-400:])
        self.assertIn('nao e primeira opcao', json.loads(r.stderr.strip().splitlines()[-1])['error'])

    def test_main_reserva_com_motivo_vai_ao_runtime_do_drama(self):
        chamadas = []
        with patch.dict(os.environ, {'SEGMIND_VOZ_RESERVA': '1', 'DRAMA_RESERVA_MOTIVO': 'fora do ar: HTTP 503'}),                 patch.object(b, 'sync', lambda: None), patch.object(b, 'machine', lambda: ({'python': 'py', 'runtime': 'drama_voice_windows.py'}, None)),                 patch.object(b, 'executar_runtime', lambda cmd: chamadas.append(cmd) or 0),                 patch.object(b, 'narrar_segmind', lambda a: self.fail('reserva não pode voltar à Segmind')),                 patch.object(sys, 'argv', ['banco_vozes.py', 'run', 'narrar', '--roteiro', 'r.json', '--saida', 'out']):
            self.assertEqual(b.main(), 0)
        self.assertEqual(chamadas, [['py', 'drama_voice_windows.py', 'narrar', '--roteiro', 'r.json', '--saida', 'out']])

    def test_main_sem_reserva_vai_a_segmind(self):
        chamado = []
        env = {k: v for k, v in os.environ.items() if k not in ('SEGMIND_VOZ_RESERVA', 'DRAMA_RESERVA_MOTIVO')}
        with patch.dict(os.environ, env, clear=True), patch.object(b, 'sync', lambda: None),                 patch.object(b, 'executar_runtime', lambda cmd: self.fail('Drama como primeira opção')),                 patch.object(b, 'narrar_segmind', lambda a: chamado.append(a) or 0),                 patch.object(sys, 'argv', ['banco_vozes.py', 'run', 'narrar', '--roteiro', 'r.json']):
            self.assertEqual(b.main(), 0)
        self.assertEqual(chamado, [['--roteiro', 'r.json']])


if __name__ == '__main__':
    unittest.main()
