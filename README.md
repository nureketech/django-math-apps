# ТүсінМат

Математика мұғалімдеріне арналған веб-платформа. Мұғалім есепті немесе тақырыпты жазады, ал жасанды интеллект «Түсін – Көр – Тексер» әдісімен оқу карточкасын жасайды: қадамдық шешім, өмірлік мысал, график және деңгейлік тест. Мұғалім карточканы тексеріп бекітеді де, оқушыларға QR-код арқылы береді.

> Серверге (өз поддоменіңізге) GitHub арқылы шығару нұсқаулығы: [Серверге шығару](#серверге-шығару-github-арқылы).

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

## Есептің суреті

Жаңа карточка жасағанда мұғалім мәтіннің орнына (немесе онымен бірге) есептің суретін жүктей алады: оқулықтың фотосы, сызба немесе скриншот. ЖИ шартты суреттен оқиды, ал сурет «Түсін» блогында (мұғалімге, проекторда және оқушыға) көрсетіледі. Суретті кейін карточка бетіндегі «Есеп» бөлімінде ауыстыруға немесе өшіруге болады.

- Суреттер `media/` папкасына сақталады. Бұл папка git-ке кірмейді, сондықтан оның сақтық көшірмесін бөлек жасаңыз.
- Сервер әр суретті 1600 пиксельге дейін кішірейтіп, JPEG форматында қайта сақтайды. Сонда телефонның метадеректері (EXIF, оның ішінде GPS орны) өшеді. Ең үлкен көлемі — 10 МБ.
- Компьютерде (`DJANGO_DEBUG=True`) суреттерді Django өзі береді. Хостингте `/media/` папкасын веб-сервер беруі керек: PythonAnywhere-де **Web → Static files** бөліміне URL `/media/`, Directory `/home/<аккаунт>/<жоба>/media` жолын қосыңыз.

## 3D модельдер (кеңістік фигуралары)

Тақырып немесе есеп кеңістік фигурасына қатысты болса (куб, параллелепипед, призма, пирамида, қиық пирамида, цилиндр, конус, қиық конус, шар), ЖИ «Көр» блогына айналдырып көруге болатын 3D модель (`solid_3d`) қояды. Жазық фигуралар бұрынғыдай 2D сызбамен көрсетіледі.

- Фигураны тінтуірмен немесе саусақпен айналдыруға, дөңгелекпен не екі саусақпен үлкейтуге болады. «Алдынан», «Бүйірінен», «Үстінен» батырмалары фигураның жазықтықтағы көріністерін көрсетеді.
- Көрінбейтін қырлар оқулықтағыдай пунктирмен сызылады. Төбелер оқулықтағыдай аталады: табаны A, B, C…, жоғарғы табаны A1, B1…, пирамида төбесі S, центрі O.
- Биіктік, диагональ, апофема, радиус сияқты кесінділер ерекше түспен, ал қималар сары түспен көрсетіледі.
- Мұғалім «Көр» блогын түзеткенде фигураның түрін, өлшемдерін және қосымша кесінділерін өзгерте алады.
- Three.js кітапханасы `core/static/vendor/three/` ішінде сақталған (тек керек бөліктері, 137 КБ gzip), сондықтан интернетсіз де жұмыс істейді.

## Тірі викторина

Карточканы сыныпқа бергенде «Тірі викторина» режимін таңдаңыз, содан кейін тапсырма бетінде **«Викторинаны бастау (проектор)»** батырмасын басыңыз.

1. Проекторда QR-код пен код шығады. Оқушылар телефонмен сканерлеп, атын жазады, ал олардың аттары экранда бірден пайда болады.
2. «Бастау» басылғанда бірінші сұрақ ашылады. Оқушылар телефоннан A/B/C/D-ның бірін басады, ал экранда «12 / 20 жауап берді» деп көрсетіледі.
3. Барлығы жауап берсе (немесе «Жауапты көрсету» басылса), әр нұсқаны қанша оқушы таңдағаны баған түрінде шығады. Дұрыс жауап пен түсіндірме және үздік бестік те көрсетіледі. Оқушы телефонында «Дұрыс! +870» немесе «Қате» және өз орнын көреді.
4. «Келесі сұрақ» → … → соңында жеңімпаздар тұғыры шығады. Толық нәтижелер мен CSV файлы бұрынғыдай «Нәтижелер» бетінде болады.

Ұпай: дұрыс жауап бірден берілсе 1000, ал 20 секундта және одан кейін берілсе 500 ұпай. Қате жауапқа 0 ұпай. Келесі қадамға бос орын (Space) немесе → пернесімен өтуге болады, яғни презентация пультімен де басқаруға болады. Нақты уақыт WebSocket-сыз жұмыс істейді: беттер серверден жаңа күйді 1–1,5 секунд сайын сұрайды, сондықтан nginx-ке қосымша баптау керек емес.

## Серверге шығару (GitHub арқылы)

Сервер: Ubuntu 22.04 немесе 24.04 (Python 3.10+), nginx және HTTPS (Let's Encrypt). Сайт поддоменде ашылады, мысалы `tusin.example.kz`. Төменде `tusin.example.kz` орнына өз поддоменіңізді жазыңыз. Дайын файлдар `deploy/` папкасында:

| Файл | Не үшін |
| --- | --- |
| `deploy/env.production.example` | сервердегі `.env` үлгісі |
| `deploy/tusinmat.service` | systemd қызметі (gunicorn) |
| `deploy/nginx.conf` | nginx: поддомен, `/static/`, `/media/`, прокси |
| `deploy/update.sh` | жаңарту: `git pull`, миграция, статикалық файлдар, қайта іске қосу |

### 0. Поддомен

DNS-те поддоменге `A` жазбасын қосыңыз: `tusin` → сервердің IP мекенжайы.

### 1. Кодты GitHub-қа жүктеу (компьютерде, бір рет)

GitHub-та бос **жабық (Private)** репозиторий ашыңыз (README-сіз), содан кейін:

```powershell
git remote add origin https://github.com/<аккаунт>/tusinmat.git
git push -u origin main
```

`.env` (API кілттері), `db.sqlite3` және `media/` GitHub-қа жүктелмейді (`.gitignore`).

### 2. Серверді дайындау (бір рет)

```bash
sudo apt update
sudo apt install -y git python3-venv python3-pip nginx certbot python3-certbot-nginx sqlite3
sudo mkdir -p /srv/tusinmat
sudo chown $USER:www-data /srv/tusinmat
```

Жабық репозиторийді серверге жүктеу үшін «deploy key» қосыңыз (тек оқуға рұқсат):

```bash
ssh-keygen -t ed25519 -f ~/.ssh/tusinmat_deploy -N "" -C "tusinmat-server"
cat ~/.ssh/tusinmat_deploy.pub
printf 'Host github.com\n  IdentityFile ~/.ssh/tusinmat_deploy\n  IdentitiesOnly yes\n' >> ~/.ssh/config
```

Шыққан жолды GitHub-та көшіріп қойыңыз: репозиторий → **Settings → Deploy keys → Add deploy key** («Allow write access» белгісін қоймаңыз). Содан кейін:

```bash
git clone git@github.com:<аккаунт>/tusinmat.git /srv/tusinmat
cd /srv/tusinmat
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### 3. Баптаулар (`.env`)

```bash
cp deploy/env.production.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(50))"   # DJANGO_SECRET_KEY үшін
nano .env
chmod 600 .env
```

`.env` ішінде мыналарды толтырыңыз: `DJANGO_SECRET_KEY`, `ALLOWED_HOSTS`, `SITE_URL` (`https://` арқылы), `OPENAI_API_KEY` және `REGISTRATION_CODE` (тіркелуге шақыру коды). Кілтті ешкімге жібермеңіз және GitHub-қа жүктемеңіз.

### 4. Дерекқор, статикалық файлдар, әкімші

```bash
mkdir -p media
.venv/bin/python manage.py migrate
.venv/bin/python manage.py collectstatic --noinput
.venv/bin/python manage.py createsuperuser
```

### 5. gunicorn (systemd) және nginx

```bash
sed "s/__USER__/$USER/" deploy/tusinmat.service | sudo tee /etc/systemd/system/tusinmat.service
sudo systemctl daemon-reload
sudo systemctl enable --now tusinmat
systemctl status tusinmat --no-pager

DOMAIN=tusin.example.kz
sed "s/tusin.example.kz/$DOMAIN/g" deploy/nginx.conf | sudo tee /etc/nginx/sites-available/tusinmat
sudo ln -s /etc/nginx/sites-available/tusinmat /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

### 6. HTTPS

```bash
sudo certbot --nginx -d $DOMAIN
```

Certbot сұрағанда HTTP-ден HTTPS-ке бағыттауды (redirect) таңдаңыз. Сайт `https://tusin.example.kz` мекенжайында ашылады, ал QR-кодтар да осы мекенжаймен жасалады.

### Жаңарту

Компьютерде өзгерісті `git push` арқылы жүктеген соң, серверде:

```bash
cd /srv/tusinmat && bash deploy/update.sh
```

### Ақаулар және сақтық көшірме

- Қателер журналы: `journalctl -u tusinmat -n 100 --no-pager`, nginx үшін `sudo tail /var/log/nginx/error.log`.
- 502 Bad Gateway шықса, `tusinmat` қызметі іске қосылмаған: журналды қараңыз (көбіне `.env` толтырылмаған болады).
- Сақтық көшірме (дерекқор мен суреттер), мысалы күн сайын cron арқылы:

  ```bash
  mkdir -p ~/backup
  sqlite3 /srv/tusinmat/db.sqlite3 ".backup '$HOME/backup/tusinmat-$(date +%F).sqlite3'"
  tar -czf ~/backup/media-$(date +%F).tar.gz -C /srv/tusinmat media
  ```

- Компьютердегі карточкаларды серверге көшіру керек болса: `sudo systemctl stop tusinmat`, содан кейін `db.sqlite3` пен `media/` папкасын `scp` арқылы `/srv/tusinmat/`-ке көшіріп, `bash deploy/update.sh` іске қосыңыз.

### Тіркелуге шақыру коды және ЖИ шығыны

Сайтқа тіркелген әр мұғалім сіздің ЖИ кілтіңізбен күніне `DAILY_GENERATION_LIMIT` (әдепкі 30) карточка жасай алады, ал оның ақысы сіздің балансыңыздан төленеді. Сондықтан интернетте `.env` ішінде **шақыру кодын** міндетті түрде қойыңыз:

```bash
REGISTRATION_CODE=MEKTEP97
```

- Тіркелу бетінде «Шақыру коды» өрісі пайда болады, кодты білмейтін адам тіркеле алмайды. Бас/кіші әріп пен бос орын ескерілмейді.
- Бірнеше код қоюға болады (үтірмен, мысалы әр мектепке бөлек): `REGISTRATION_CODE=MEKTEP97,LYCEUM12`. Кодты ауыстырсаңыз, бұрын тіркелген мұғалімдер кіре береді.
- Бір IP-ден 10 рет қате код терілсе, тіркелу 15 минутқа жабылады.
- Өзгерткен соң: `sudo systemctl restart tusinmat`.

Шығынды OpenAI кабинетінде (Usage) бақылап, онда ай сайынғы шекті (budget limit) де қойыңыз.

## Тесттер

```powershell
.venv\Scripts\python.exe manage.py test
```

Жауапты тексеруші (`core/checker.py`) жаңартылса, бар карточкалардың «✓ / ⚠» белгісін қайта есептеу керек (мазмұны мен күйі өзгермейді, `--dry-run` тек өзгерістерді көрсетеді):

```powershell
.venv\Scripts\python.exe manage.py recheck_cards
```

## Стиль (Tailwind CSS)

Дайын CSS файлы (`assets/dist/css/tailwind.css`) жобаға қосылған, сондықтан оны қайта жинау міндетті емес. Шаблондарды өзгертсеңіз, CSS-ті қайта жинаңыз (бірінші рет Tailwind бағдарламасы интернеттен жүктеледі):

```powershell
.venv\Scripts\python.exe manage.py tailwind build
```

## Интернетсіз жұмыс

Барлық JavaScript кітапханалары мен қаріптер `core/static/vendor` ішінде сақталған, CDN қолданылмайды. Сондықтан жоба ноутбукте интернетсіз де толық ашылады (тек ЖИ генерациясы интернетті қажет етеді).
