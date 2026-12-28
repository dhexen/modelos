import json, os, subprocess, sys, tempfile, time, unittest, unittest.mock
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import vigia, validar

AHORA = time.time()
def m(id_, prov="openrouter", ctx=128000, razona=True, dias=30, entrada=("text",), salida=("text",)):
    return {"id": id_, "proveedor": prov, "contexto": ctx, "creado": AHORA - dias * 86400, "razona": razona,
            "entrada": list(entrada), "salida": list(salida)}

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


    def test_ranking_sin_diminutos_ni_opacos_arriba(self):
        cat = [m("liquid/lfm-3-1.7b:free"), m("rara/opaco:free"), m("b/mid-120b:free"), m("x/toolcall:free")]
        ok = [x for x in cat if not vigia.NO_VALEN.search(x["id"])]
        ids = [x["id"] for x in vigia.puntuar(ok, "traduccion", AHORA)]
        self.assertNotIn("liquid/lfm-3-1.7b:free", ids)  # demasiado pequeño
        self.assertNotIn("x/toolcall:free", ids)          # no es para texto libre
        self.assertEqual(ids[0], "b/mid-120b:free")       # el de tamaño conocido gana al opaco

    def test_cada_tarea_su_tipo_de_ia(self):
        cat = [m("a/texto-120b:free"), m("b/pinta-30b:free", salida=("image",)),
               m("c/mira-90b:free", entrada=("text", "image")), m("whisper-large-v3", "groq", entrada=("audio",))]
        texto = {"perfil": "general"}
        imagen = {"perfil": "general", "salida": ["image"]}
        ver = {"perfil": "general", "entrada": ["text", "image"]}
        self.assertEqual({x["id"] for x in cat if vigia.apto(x, texto)}, {"a/texto-120b:free", "c/mira-90b:free"})
        self.assertEqual([x["id"] for x in cat if vigia.apto(x, imagen)], ["b/pinta-30b:free"])
        self.assertEqual([x["id"] for x in cat if vigia.apto(x, ver)], ["c/mira-90b:free"])
        self.assertEqual(vigia.modalidades_groq("whisper-large-v3"), (["audio"], ["text"]))

    def _tirada(self, d, notas, previo=None):
        """Una tirada de traduccion-lotes con la prueba fingida (nota por modelo) → elegidos.json."""
        cat = CAT + [m("openai/gpt-oss-20b", "groq", dias=1)]
        fcat = Path(d) / "cat.json"; fcat.write_text(json.dumps(cat))
        eleg = Path(d) / "elegidos.json"
        if previo is not None:
            eleg.write_text(json.dumps(previo))
        orig = validar.validar
        validar.validar = lambda clave, cfg, mod, prov, b, **k: {
            "puntuacion": notas.get(mod, 0.7), "aprobado": notas.get(mod, 0.7) >= 0.65, "segundos_lote": 3}
        try:
            vigia.main(["--offline", str(fcat), "--tarea", "traduccion-lotes", "--publicar", "--elegidos", str(eleg)])
        finally:
            validar.validar = orig
        return json.loads(eleg.read_text(encoding="utf-8"))

    def test_publica_titular_y_reservas_por_nota(self):
        with tempfile.TemporaryDirectory() as d:
            e = self._tirada(d, {"b/mid-120b:free": 0.9, "openai/gpt-oss-120b": 0.8})
            lista = e["tareas"]["traduccion-lotes"]["modelos"]
            self.assertEqual(len(lista), 3)
            self.assertEqual(lista[:2], ["b/mid-120b:free", "openai/gpt-oss-120b"])  # manda la nota
            self.assertNotIn("openai/gpt-oss-20b", lista)  # el titular del corrector, excluido
            self.assertNotIn("c/x-lite-500b:free", lista)

    def test_sin_tres_aprobados_se_queda_la_anterior(self):
        previo = {"tareas": {"traduccion-lotes": {"proyecto": "p", "modelos": ["x/1", "y/2", "z/3"]}}}
        with tempfile.TemporaryDirectory() as d:
            e = self._tirada(d, {k["id"]: 0.1 for k in CAT}, previo)  # nadie aprueba
            self.assertEqual(e["tareas"]["traduccion-lotes"]["modelos"], ["x/1", "y/2", "z/3"])

    def test_sin_publicar_no_escribe(self):
        with tempfile.TemporaryDirectory() as d:
            fcat = Path(d) / "cat.json"; fcat.write_text(json.dumps(CAT))
            eleg = Path(d) / "elegidos.json"
            orig = validar.validar
            validar.validar = lambda *a, **k: {"puntuacion": 0.9, "aprobado": True}
            try:
                vigia.main(["--offline", str(fcat), "--tarea", "traduccion-lotes", "--elegidos", str(eleg)])
            finally:
                validar.validar = orig
            self.assertFalse(eleg.exists())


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
        self.assertEqual([x["id"] for x, _ in top], ["b/mid-120b:free", "openai/gpt-oss-120b"])
        self.assertEqual(len(filas), 3)


class TestCasosYJson(unittest.TestCase):
    def test_crear_casos_srt(self):
        import crear_casos
        en = "1\n00:00:01,000 --> 00:00:03,000\nGood morning.\n\n2\n00:00:04,000 --> 00:00:06,000\n<i>Where is it?</i>\n"
        es = "1\n00:00:01,100 --> 00:00:03,100\nBuenos días.\n\n2\n00:00:04,100 --> 00:00:06,000\n¿Dónde está?\n"
        pares = crear_casos.emparejar_subs(crear_casos.leer_subs(en), crear_casos.leer_subs(es))
        self.assertEqual(pares, [{"entrada": "Good morning.", "esperado": "Buenos días."},
                                 {"entrada": "Where is it?", "esperado": "¿Dónde está?"}])

    def test_casos_ted_del_repo(self):
        casos = json.loads((Path(vigia.AQUI) / "validacion" / "traduccion-en-es.json").read_text(encoding="utf-8"))
        self.assertEqual(len(casos), 200)
        self.assertTrue(all(c["entrada"].strip() and c["esperado"].strip() for c in casos))


class TestLento(unittest.TestCase):
    def test_modelo_lento_no_aprueba(self):
        import validar
        cfg = {"tipo": "texto_referencia", "casos": "c.json", "lote": 2, "max_segundos_lote": 0.05}
        def lento(mod, prov, prompt):
            time.sleep(0.1)
            return "\n".join(l for l in prompt.splitlines() if l[:1].isdigit())
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "c.json").write_text(json.dumps([{"entrada": "a", "esperado": "a"}, {"entrada": "b", "esperado": "b"}]))
            r = validar.evaluar_texto(cfg, "m", "groq", d, lento)
            self.assertEqual(r["similitud"], 1.0)
            self.assertFalse(r["aprobado"])  # traduce perfecto pero tarda demasiado


class TestPresupuesto(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.orig = validar.RUTA_CACHE
        validar.RUTA_CACHE = Path(self.d.name) / "cache.json"  # nunca tocar la caché real

    def tearDown(self):
        validar.RUTA_CACHE = self.orig
        self.d.cleanup()

    def test_texto_sin_cupo_no_gasta_ni_guarda(self):
        (Path(self.d.name) / "c.json").write_text(json.dumps([{"entrada": "a", "esperado": "a"}] * 5))
        cfg = {"tipo": "texto_referencia", "casos": "c.json", "lote": 2}  # 3 peticiones
        llamado = []
        r = validar.validar("t", cfg, "m", "groq", self.d.name, llamar=lambda *a: llamado.append(1) or "", cupo={"groq": 2})
        self.assertTrue(r.get("sin_cupo")); self.assertEqual(llamado, [])
        self.assertFalse(validar.RUTA_CACHE.exists())

    def test_comando_a_medias_no_se_guarda_y_descuenta(self):
        salida = {"puntuacion": 0.5, "aprobado": False, "completo": False, "progreso": "40/100", "gastadas": {"groq": 40}}
        cfg = {"tipo": "comando", "comando": [sys.executable, "-c",
               "import os,json;print('frase de alumno que no debe salir');print(json.dumps(%r) if os.environ['VIGIA_CUPO_GROQ']=='40' else '{}')" % salida]}
        r = validar.validar("t", cfg, "m", "groq", self.d.name, cupo={"groq": 40})
        self.assertFalse(r["completo"]); self.assertEqual(r["gastadas"], {"groq": 40}); self.assertEqual(r["progreso"], "40/100")
        self.assertNotIn("alumno", json.dumps(r))
        self.assertFalse(validar.RUTA_CACHE.exists())

    def test_comando_que_falla_no_ensena_su_salida(self):
        cfg = {"tipo": "comando", "comando": [sys.executable, "-c", "print('dato privado'); raise SystemExit(3)"]}
        r = validar.validar("t", cfg, "m", "groq", self.d.name, cupo={"groq": 5})
        self.assertIn("código 3", r["error"]); self.assertNotIn("privado", r["error"])

    def test_tope_por_tarea(self):
        self.assertEqual(vigia.cupo_de_tarea({"groq": 100, "openrouter": 30}, {"cupo": {"openrouter": 20}}, {"openrouter": 15}),
                         {"groq": 100, "openrouter": 5})
        self.assertIsNone(vigia.cupo_de_tarea(None, {}, {}))

    def test_gemini_enrutable_y_filtro_de_proveedor(self):
        g = m("gemini-3.5-flash", "gemini")
        self.assertTrue(vigia.compatible(g))
        self.assertFalse(vigia.apto(m("openai/gpt-oss-120b", "groq"), {"proveedores": ["gemini"]}))
        self.assertTrue(vigia.apto(g, {"proveedores": ["gemini"]}))


import preparar


class TestProyectosJson(unittest.TestCase):
    """La configuración real: cada tarea con prueba se puede lanzar y no se pasa del presupuesto."""

    def setUp(self):
        self.cfg = json.loads((Path(vigia.__file__).parent / "proyectos.json").read_text(encoding="utf-8"))

    def test_comandos_tienen_repo_y_casos_existen(self):
        for t in self.cfg["tareas"]:
            v = t.get("validacion") or {}
            if v.get("tipo") == "comando":
                self.assertIn(t["proyecto"], self.cfg["repos"], t["id"])
                self.assertTrue(any("{modelo}" in a for a in v["comando"]), t["id"])
            elif v.get("tipo") == "texto_referencia":
                self.assertTrue((vigia.AQUI / v["casos"]).exists(), t["id"])

    def test_topes_de_tarea_caben_en_el_presupuesto(self):
        pres = self.cfg["presupuesto"]
        for t in self.cfg["tareas"]:
            for p, n in (t.get("cupo") or {}).items():
                self.assertLessEqual(n, pres[p], f"{t['id']} {p}")

    def test_preparar_solo_descarga_lo_que_hace_falta(self):
        self.assertEqual(preparar.necesarios(self.cfg), ["dhexen__hellotalk", "dhexen__grimorio-del-master"])
        self.assertEqual(preparar.necesarios(self.cfg, "traduccion-ja-es"), [])
        self.assertEqual(preparar.necesarios(self.cfg, "grimorio-ia"), ["dhexen__grimorio-del-master"])

    def test_preparar_sin_token_no_descarga(self):
        with tempfile.TemporaryDirectory() as d:
            env = {k: v for k, v in os.environ.items() if k != "PROYECTOS_TOKEN"}
            with unittest.mock.patch.dict(os.environ, env, clear=True):
                self.assertEqual(preparar.main(["--base", d]), 0)
            self.assertEqual(list(Path(d).iterdir()), [])


class TestDiagnostico(unittest.TestCase):
    def test_comando_distingue_descarga_fichero_y_secretos(self):
        cfg = {"tipo": "comando", "comando": ["node", "medir.mjs"], "requiere": "medir.mjs",
               "env": {"URL": "HELLO_URL", "KEY": "HELLO_KEY"}}
        with tempfile.TemporaryDirectory() as d, unittest.mock.patch.dict(os.environ, {"HELLO_URL": "valor_privado"}, clear=True):
            proyecto = Path(d) / "p"
            no_descargado = vigia.diagnostico_comando(cfg, proyecto, "p")
            self.assertIn("PROYECTOS_TOKEN", no_descargado)
            self.assertIn("HELLO_KEY", no_descargado)
            self.assertNotIn("valor_privado", no_descargado)
            self.assertNotIn("HELLO_URL", no_descargado)
            proyecto.mkdir()
            self.assertIn("falta p/medir.mjs", vigia.diagnostico_comando(cfg, proyecto, "p"))
            (proyecto / "medir.mjs").touch()
            self.assertEqual(vigia.diagnostico_comando(cfg, proyecto, "p"), "faltan secretos: HELLO_KEY")
            self.assertEqual(vigia.diagnostico_comando(cfg, proyecto, "p", comprobar_secretos=False), "")

    def test_proveedor_sin_clave_solo_nombre_y_tarea_relevante(self):
        tareas = [{"proveedores": ["gemini"], "validacion": {"tipo": "comando"}}]
        with unittest.mock.patch.dict(os.environ, {"GROQ_API_KEY": "valor_privado"}, clear=True):
            self.assertEqual(vigia.avisos_proveedores(tareas), ["⚠ falta GEMINI_API_KEY: no se puede medir con gemini"])
            self.assertEqual(vigia.avisos_proveedores([]), [])

    def test_429_no_es_nota_no_cachea_y_cuenta_intentos_reales(self):
        from urllib.error import HTTPError
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            (base / "c.json").write_text(json.dumps([{"entrada": "a", "esperado": "a"}] * 5))
            cfg = {"tipo": "texto_referencia", "casos": "c.json", "lote": 2}
            llamados = []
            def limite(*args):
                llamados.append(1)
                if len(llamados) == 1:
                    raise HTTPError("https://example.invalid", 429, "dato privado", {}, None)
                return "\n".join(l for l in args[-1].splitlines() if l[:1].isdigit())
            with unittest.mock.patch.object(validar, "RUTA_CACHE", base / "cache.json"):
                r = validar.validar("t", cfg, "m", "groq", d, llamar=limite, cupo={"groq": 3})
                self.assertFalse(r["aprobado"])
                self.assertTrue(r["aplazado"])
                self.assertNotIn("puntuacion", r)
                self.assertIn("HTTP 429", r["error"])
                self.assertNotIn("dato privado", r["error"])
                self.assertEqual(r["gastadas"], {"groq": 1})
                self.assertFalse(validar.RUTA_CACHE.exists())
                siguiente = validar.validar("t", cfg, "m", "groq", d, llamar=limite, cupo={"groq": 3})
                self.assertTrue(siguiente["aprobado"])
                self.assertEqual(siguiente["gastadas"], {"groq": 3})
                self.assertTrue(validar.RUTA_CACHE.exists())

    def test_clave_de_texto_ausente_no_gasta(self):
        with tempfile.TemporaryDirectory() as d, unittest.mock.patch.dict(os.environ, {}, clear=True):
            base = Path(d)
            (base / "c.json").write_text(json.dumps([{"entrada": "a", "esperado": "a"}]))
            cfg = {"tipo": "texto_referencia", "casos": "c.json", "lote": 2}
            with unittest.mock.patch.object(validar, "RUTA_CACHE", base / "cache.json"), \
                 unittest.mock.patch("urllib.request.urlopen") as red:
                r = validar.validar("t", cfg, "m", "groq", d, cupo={"groq": 1})
                self.assertTrue(r["aplazado"])
                self.assertEqual(r["gastadas"], {})
                self.assertNotIn("puntuacion", r)
                red.assert_not_called()

    def test_informe_distingue_429_y_conserva_elegidos(self):
        import contextlib, io
        previo = {"tareas": {"traduccion-lotes": {"modelos": ["x/1", "y/2", "z/3"]}}}
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            fcat = base / "cat.json"; fcat.write_text(json.dumps(CAT))
            eleg = base / "elegidos.json"; eleg.write_text(json.dumps(previo))
            salida = io.StringIO()
            aplazado = {"aprobado": False, "aplazado": True, "error": "HTTP 429: límite de solicitudes", "gastadas": {}}
            with unittest.mock.patch.object(validar, "validar", return_value=aplazado), contextlib.redirect_stdout(salida):
                self.assertEqual(vigia.main(["--offline", str(fcat), "--tarea", "traduccion-lotes", "--publicar", "--elegidos", str(eleg)]), 0)
            self.assertIn("—", salida.getvalue())
            self.assertIn("no evaluado (HTTP 429", salida.getvalue())
            self.assertNotIn("0.000", salida.getvalue())
            self.assertEqual(json.loads(eleg.read_text())["tareas"], previo["tareas"])

    def test_traducciones_limitadas_a_los_proveedores_del_buzon(self):
        cfg = json.loads((vigia.AQUI / "proyectos.json").read_text(encoding="utf-8"))
        tareas = [t for t in cfg["tareas"] if t["id"] in {"traduccion-lotes", "traduccion-ja-es"}]
        self.assertEqual(len(tareas), 2)
        for t in tareas:
            self.assertEqual(set(t["proveedores"]), {"openrouter", "groq"})
            self.assertFalse(vigia.apto(m("gemma-4-31b-it", "gemini"), t))
            self.assertTrue(vigia.apto(m("google/gemma-4-31b-it:free", "openrouter"), t))
            self.assertEqual(t["min_publicar"], 3)
            self.assertEqual(t["validacion"]["minimo_similitud"], 0.65)
            self.assertEqual(t["validacion"]["max_segundos_lote"], 45)
