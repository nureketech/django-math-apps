# ТүсінМат

Математика мұғалімдеріне арналған веб-платформа. Мұғалім есепті немесе тақырыпты жазады, ал жасанды интеллект «Түсін – Көр – Тексер» әдісімен оқу карточкасын жасайды: қадамдық шешім, өмірлік мысал, график және деңгейлік тест. Мұғалім карточканы тексеріп бекітеді де, оқушыларға QR-код арқылы береді.

> Бұл README жоба аяқталғанда толықтырылады (PythonAnywhere-ге шығару нұсқаулығы 6-кезеңде қосылады).

## Компьютерде іске қосу (Windows)

Алдын ала керек: **Python 3.12 немесе одан жаңа** ([python.org](https://www.python.org/downloads/)). Орнатқанда «Add python.exe to PATH» белгісін қойыңыз.

1. PowerShell-ді жоба папкасында ашыңыз.
2. Виртуалды орта жасап, кітапханаларды орнатыңыз:

   ```powershell
   py -m venv .venv
   ```

   ```powershell
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. Баптау файлын жасаңыз: `.env.example` файлын `.env` деп көшіріп, ішін толтырыңыз. Компьютерде жұмыс істеу үшін мыналар жеткілікті:

   ```text
   DJANGO_SECRET_KEY=кез-келген-ұзын-кездейсоқ-мәтін
   DJANGO_DEBUG=True
   ALLOWED_HOSTS=localhost,127.0.0.1,*
   SITE_URL=http://127.0.0.1:8000

   AI_PROVIDER=openai
   OPENAI_API_KEY=сіздің-кілтіңіз
   ```

   ЖИ ретінде ChatGPT (OpenAI) немесе Claude (Anthropic) қолдануға болады — `AI_PROVIDER` жолымен таңдайсыз:

   | Провайдер | `.env` | Кілт қайдан алынады |
   | --- | --- | --- |
   | ChatGPT | `AI_PROVIDER=openai`, `OPENAI_API_KEY=...`, `OPENAI_MODEL=gpt-5.4-mini` | <https://platform.openai.com/api-keys> |
   | Claude | `AI_PROVIDER=anthropic`, `ANTHROPIC_API_KEY=...`, `ANTHROPIC_MODEL=claude-sonnet-5-5` | <https://console.anthropic.com> |

   Екеуі де ақылы (токен бойынша): бір карточка шамамен бірнеше цент тұрады. Кілтті ешкімге жібермеңіз және чатқа жазбаңыз — ол тек `.env` файлында тұрады.

   ЖИ дұрыс бапталғанын тексеру (бірінші команда ақысыз, екіншісі бір генерация жұмсайды):

   ```powershell
   .venv\Scripts\python.exe manage.py try_ai --models
   ```

   ```powershell
   .venv\Scripts\python.exe manage.py try_ai
   ```

4. Деректер қорын дайындаңыз және әкімші аккаунтын жасаңыз:

   ```powershell
   .venv\Scripts\python.exe manage.py migrate
   ```

   ```powershell
   .venv\Scripts\python.exe manage.py createsuperuser
   ```

5. Серверді іске қосыңыз да, браузерде <http://127.0.0.1:8000> ашыңыз:

   ```powershell
   .venv\Scripts\python.exe manage.py runserver
   ```

Әкімші панелі: <http://127.0.0.1:8000/admin/>.

## Сыныпта ноутбуктен іске қосу (Wi-Fi арқылы)

Интернет болмаса да, оқушылар телефоннан тест тапсыра алады — ноутбук пен телефондар бір Wi-Fi желісінде (немесе ноутбуктің хот-спотында) болса жеткілікті.

1. `.env` файлында `ALLOWED_HOSTS=localhost,127.0.0.1,*` тұрғанын тексеріңіз.
2. Серверді желіге ашық етіп іске қосыңыз (Windows брандмауэрі рұқсат сұраса, «Рұқсат ету» батырмасын басыңыз):

   ```powershell
   .venv\Scripts\python.exe manage.py runserver 0.0.0.0:8000
   ```

3. Ноутбуктің желідегі мекенжайын біліңіз — «IPv4 Address» жолы, мысалы `192.168.1.5`:

   ```powershell
   ipconfig
   ```

4. Браузерде сайтты `http://192.168.1.5:8000` арқылы ашыңыз (`127.0.0.1` арқылы емес). Сонда QR-код телефондар аша алатын мекенжаймен жасалады.

## Тесттер

```powershell
.venv\Scripts\python.exe manage.py test
```

## Стиль (Tailwind CSS)

Дайын CSS файлы (`assets/dist/css/tailwind.css`) жобаға қосылған, сондықтан оны қайта жинау міндетті емес. Шаблондарды өзгертсеңіз, CSS-ті қайта жинаңыз (бірінші рет Tailwind бағдарламасы интернеттен жүктеледі):

```powershell
.venv\Scripts\python.exe manage.py tailwind build
```

## Интернетсіз жұмыс

Барлық JavaScript кітапханалары мен қаріптер `core/static/vendor` ішінде сақталған, CDN қолданылмайды. Сондықтан жоба ноутбукте интернетсіз де толық ашылады (тек ЖИ генерациясы интернетті қажет етеді).
