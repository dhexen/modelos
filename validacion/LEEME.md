# Casos de validación

- `traduccion-en-es.json`: 200 frases (5 bloques de 40 seguidas) del corpus **TED2020 v1** de OPUS, par inglés-español, con su traducción humana. Fuente: <https://opus.nlpl.eu/TED2020-v1.php>. Las charlas son de TED Conferences y se publican con licencia CC BY-NC-ND 4.0. Aquí se usan sin cambios y solo para medir modelos, sin fines comerciales.

  Cita del corpus: Reimers, N. y Gurevych, I. (2020). *Making Monolingual Sentence Embeddings Multilingual using Knowledge Distillation*. EMNLP 2020.

- `ejemplo-formato.json`: el formato que espera la prueba `texto_referencia`, `[{"entrada": …, "esperado": …}]`.
