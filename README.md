# Домашнее задание: теория информации и RSA

Веб-приложение без JavaScript. Логика реализована на Python, HTML вынесен в папку `templates`, оформление находится в `styles.css`.

## Запуск

```bash
python server.py
```

Если порт `8000` занят:

```bash
python server.py 8001
```

После запуска откройте адрес из терминала, например:

```text
http://127.0.0.1:8000
```

## Страницы

- `/` - главная страница.
- `/channel` - расчет пропускной способности линии связи.
- `/rsa` - демонстрация RSA.

## Окружение

Через `venv`:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Через conda:

```bash
conda env create -f environment.yml
conda activate ti-rsa-python
```

Внешние зависимости не требуются.
