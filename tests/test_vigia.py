import json, os, subprocess, sys, tempfile, time, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import vigia

AHORA = time.time()
def m(id_, prov="openrouter", ctx=128000, razona=True, dias=30):
    return {"id": id_, "proveedor": prov, "contexto": ctx, "creado": AHORA - dias * 86400, "razona": razona, "texto": True}

CAT = [m("a/big-400b:free"), m("b/mid-120b:free"), m("c/small-8b:free"), m("c/x-lite-500b:free"),
       m("openai/gpt-oss-120b", "groq"), m("llama-3.3-70b-versatile", "groq"), m("z/embed-1b:free")]


class Tests(unittest.TestCase):
    def test_tamano(self):
        self.assertEqual(vigia.parametros_b("nvidia/nemotron-3-ultra-550b-a55b:free"), 550)
        self.assertEqual(vigia.parametros_b("sin-numero"), 0)

    def test_elige_tres_y_excluye(self):
        top = vigia.elegir(CAT, {"perfil": "precision", "excluir": ["lite"]}, AHORA)
        ids = [x["id"] for x in top]
        self.assertEqual(len(ids), 3)
        self.assertNotIn("c/x-lite-500b:free", ids)       # excluido
        self.assertNotIn("z/embed-1b:free", ids)          # no sirve
        self.assertNotIn("llama-3.3-70b-versatile", ids)  # no enrutable
        self.assertEqual(ids[0], "a/big-400b:free")
        self.assertEqual({x["proveedor"] for x in top}, {"openrouter", "groq"})

    def test_aplicar_env(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / ".env"
            f.write_text("A=1\nCLAVE=viejo   # nota\n")
            ok, _ = vigia.aplicar_env({"clave": "CLAVE"}, f, ["x", "y"])
            self.assertTrue(ok)
            self.assertEqual(f.read_text(), "A=1\nCLAVE=x,y   # nota\n")
            self.assertFalse(vigia.aplicar_env({"clave": "CLAVE"}, f, ["x", "y"])[0])
            self.assertFalse(vigia.aplicar_env({"clave": "OTRA"}, f, ["x"])[0])

    def test_main_aplica_y_commitea(self):
        with tempfile.TemporaryDirectory() as d:
            for p in ("dhexen__hellotalk", "dhexen__ani-web-arr"):
                (Path(d) / p).mkdir()
            h = Path(d) / "dhexen__hellotalk"
            (h / ".env.example").write_text("CORRECTOR_SUPLENTES=viejo\nANI_WEB_MODELOS=viejo\n")
            for c in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "i"]):
                subprocess.run(["git", "-C", str(h), *c], check=True)
            cat = Path(d) / "cat.json"; cat.write_text(json.dumps(CAT))
            base = ["--offline", str(cat), "--base", d, "--aplicar"]
            vigia.main(base)  # la prueba declarada no tiene casos: no se toca nada
            self.assertEqual((h / ".env.example").read_text(), "CORRECTOR_SUPLENTES=viejo\nANI_WEB_MODELOS=viejo\n")
            casa = Path(d) / "casa"; casa.mkdir()
            (casa / ".ani-web.json").write_text('{"otra": 1}')
            viejo, os.environ["HOME"] = os.environ.get("HOME"), str(casa)  # nunca tocar el HOME real
            try:
                vigia.main(base + ["--sin-validar"])
            finally:
                os.environ["HOME"] = viejo
            datos = json.loads((casa / ".ani-web.json").read_text())
            self.assertEqual(datos["otra"], 1)
            self.assertEqual(len(datos["traducir_modelos"].split(",")), 3)
            self.assertEqual((h / ".env.example").read_text(), "CORRECTOR_SUPLENTES=viejo\nANI_WEB_MODELOS=viejo\n")  # delegado


import validar

class TestValidacion(unittest.TestCase):
    def _casos(self, d, n=6):
        (Path(d) / "validacion").mkdir()
        (Path(d) / "validacion" / "c.json").write_text(json.dumps(
            [{"entrada": f"line {i}", "esperado": f"línea {i}"} for i in range(n)]))

    def test_texto_perfecto_y_con_hueco(self):
        cfg = {"tipo": "texto_referencia", "casos": "validacion/c.json", "lote": 4}
        def bueno(mod, prov, prompt):
            return "\n".join(l.replace("line", "línea").replace("|", "|", 1) for l in prompt.splitlines() if "|" in l and l[0].isdigit())
        def malo(mod, prov, prompt):  # se come una línea
            return "\n".join(bueno(mod, prov, prompt).splitlines()[1:])
        with tempfile.TemporaryDirectory() as d:
            self._casos(d)
            r = validar.evaluar_texto(cfg, "m", "openrouter", d, bueno)
            self.assertTrue(r["aprobado"]); self.assertEqual(r["exacto"], 1.0)
            r = validar.evaluar_texto(cfg, "m", "openrouter", d, malo)
            self.assertFalse(r["aprobado"]); self.assertLess(r["cobertura"], 1.0)

    def test_comando(self):
        cfg = {"comando": [sys.executable, "-c", "import sys;print('ruido');print('{\"puntuacion\":0.8,\"aprobado\":true}')", "{modelo}"]}
        r = validar.evaluar_comando(cfg, "m", "groq", ".")
        self.assertEqual((r["puntuacion"], r["aprobado"]), (0.8, True))

    def test_tareas_con_validacion_distinta(self):
        tarea = lambda minimo: {"proyecto": "p", "perfil": "precision", "excluir": [], "candidatos": {"max_evaluar": 4},
                                "validacion": {"tipo": "comando", "comando": [sys.executable, "-c", "print('x')"]}}
        cat = [m("a/big-400b:free"), m("b/mid-120b:free"), m("openai/gpt-oss-120b", "groq")]
        # puntuación distinta por modelo: manda la prueba, no el tamaño
        notas = {"a/big-400b:free": 0.5, "b/mid-120b:free": 0.9, "openai/gpt-oss-120b": 0.7}
        orig = validar.validar
        validar.validar = lambda clave, cfg, mod, prov, base, **k: {"puntuacion": notas[mod], "aprobado": notas[mod] >= 0.6}
        try:
            top, filas = vigia.elegir_validado(cat, tarea(3), "/tmp", "t")
        finally:
            validar.validar = orig
        self.assertEqual([x["id"] for x in top], ["b/mid-120b:free", "openai/gpt-oss-120b"])
        self.assertEqual(len(filas), 3)


class TestCasosYJson(unittest.TestCase):
    def test_crear_casos_srt(self):
        import crear_casos
        en = "1\n00:00:01,000 --> 00:00:03,000\nGood morning.\n\n2\n00:00:04,000 --> 00:00:06,000\n<i>Where is it?</i>\n"
        es = "1\n00:00:01,100 --> 00:00:03,100\nBuenos días.\n\n2\n00:00:04,100 --> 00:00:06,000\n¿Dónde está?\n"
        pares = crear_casos.emparejar_subs(crear_casos.leer_subs(en), crear_casos.leer_subs(es))
        self.assertEqual(pares, [{"entrada": "Good morning.", "esperado": "Buenos días."},
                                 {"entrada": "Where is it?", "esperado": "¿Dónde está?"}])

    def test_aplicar_json_conserva_claves(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "a.json"
            self.assertFalse(vigia.aplicar_json({"clave": "k"}, f, ["x"])[0])  # no existe: no lo crea
            f.write_text('{"otra": 1}')
            self.assertTrue(vigia.aplicar_json({"clave": "k"}, f, ["x", "y"])[0])
            self.assertEqual(json.loads(f.read_text()), {"otra": 1, "k": "x,y"})
