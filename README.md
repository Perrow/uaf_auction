
# UAF Auction program

This program are to be used during an auction or a fleamarket by an aquarium club or similar organisation.

1. It can handle registration of sellers and the registration of items to sell. This can be categorised by categories defined in a database.

2. It can generate labeles (pdf) and economic reports.

3. It registers price of items sold as well as if it was sold at auction or fleamarket.



## Requirements

This is a client server program written in Python (tested with Python 3.12), HTML5, JavaScript and CSS with Bootstrap.
It is meant to be run on a Linux (tested on Ubuntu) server with Apache, but should run on other python compatible servers.

### Install and setup of webserver on Linux (Ubuntu / Raspbian)
Tested on Ubuntu 14.04, 16.04, Linux Mint 18, Raspbian 2017-03-02-raspbian-jessie-lite and 
piOS Raspbian 11 Bullseye (2022-11-22).
.

This file describes the installation on a Raspberry pi with Raspbian 11 in the folder /home/pi/uaf.

Install apache with Python3 support:

```
sudo apt-get update
sudo apt-get upgrade

sudo apt-get install apache2
sudo apt-get install libapache2-mod-wsgi-py3 python3-dev
```

Enable mod_wsgi, need for running python under apache.
```
sudo a2enmod wsgi 
```

Download the code from gitlab, requires ssh-keys to access gitlab:
```
sudo apt-get install git
git clone git@gitlab.com:kristianpersson/uaf_auction.git
mv uaf_auction/ uaf/
```
Or copy the code in another way, but place it in /home/pi/uaf.


For apache 2.4 the uaf.conf file should look like this, if the program is in the folder /home/pi/uaf.
```
<VirtualHost *:80>

                WSGIDaemonProcess uaf user=pi group=pi threads=5 home=/home/pi/uaf
                WSGIScriptAlias / /home/pi/uaf/uaf.wsgi

                <Directory /home/pi/uaf/>
                     WSGIProcessGroup uaf
                     WSGIApplicationGroup %{GLOBAL}

                     WSGIScriptReloading On
                     Require all granted
                </Directory>

                LogLevel warn
                CustomLog ${APACHE_LOG_DIR}/access.log combined
</VirtualHost>
```

If the server has an domain name (like auction.uaf.se) and the program is to be accessed via that, then 
add the line:

```
ServerName auction.uaf.se
```
As the first line after <VirtualHost *:80>.
 

Copy the conf-file to /etc/apache2/sites-available\
```
sudo cp uaf.conf /etc/apache2/sites-available/
```

Deactivate the default website, and activate the flask-site.
```
sudo a2dissite 000-default.conf 
sudo a2ensite uaf.conf
sudo systemctl reload apache2
```

Point Apache's `WSGIScriptAlias` at the repository's `uaf.wsgi` file. If
your server has a custom WSGI script, update it once to use the same startup
function (keep the repository directory on Python's import path).

```python
from application import get_application

application = get_application()
```

Local development uses `python run_dev.py`. Both startup paths register the
same routes and initialize the same database extensions.

### Python3

If needed:
```
sudo apt-get install python3-pip 
```

Always upgrade pip to the latest version:
```
sudo pip3 install --upgrade pip
```

Install build-essentials 
```
sudo apt-get install build-essential
```

Install rust for compilation of bcrypt. Rust must be version 1.56 or later.
On raspberry pi I did not manage to get rust working, so use an older version of bcrypt 3.2.2 
which is not dependent on rust.

```
curl https://sh.rustup.rs -sSf | sh
```

Needed Python libraries:

* flask
* flask_login
* reportlab
* bcrypt

Install with pip:
```
sudo pip3 install flask_login
sudo pip3 install reportlab
sudo pip3 install bcrypt
or
sudo pip3 install bcrypt==3.2.2
```
In order to install bcrypt on Ubuntu 14.04 and Rasbian, libffi-dev was needed:
```
sudo apt-get install  libffi-dev
```

If internal server error, check the error log for error messages:
```
tail -n 20 /var/log/apache2/error.log
```

If PIL error in logfile:
```
>>> from PIL import Image
Traceback (most recent call last):
  File "<stdin>", line 1, in <module>
  File "/usr/local/lib/python3.9/dist-packages/PIL/Image.py", line 100, in <module>
    from . import _imaging as core
ImportError: libopenjp2.so.7: cannot open shared object file: No such file or directory
```
Uninstall and reinstall of Pillow might solve the problem:
```
sudo pip3 uninstall Pillow
sudo pip3 install Pillow
```

### Configure the program
#### Config file
The program has a config file that gives the location and name of the database.
Copy the example config file and edit the content.
```
cp config.cfg.example config.cfg
```

Content of config file:
```
SECRET_KEY='a secret string'
DATABASE='auktion_generated.db3'
GMAILUSER='username@gmail.com'
GMAILPASSWORD='password'
```

The most important is DATABASE which is the name of the database.
SECRET_KEY generates the key for cookies and should be a random string.
GMAILUSER and GMAILPASSWORD was used to send notification emails from this gmail account when users are 
created and posts are added. In Settings under Administration menu on the webinterface the reciving mailaddress
can be given, empty means no emails are sent.
The mail function does not work anymore as Google has increased the security for Google accounts.

#### Database

The application creates an empty database or migrates an existing database at
startup, using the `DATABASE` path in `config.cfg`. Its parent directory must
exist and be writable by the application user.

For a new installation, create the first administrator from the application
directory using the same Python environment as the application.

```bash
python -m flask --app application:get_application create-admin
```

The command prompts for name, email and password. Sign in with that account
and use the administration menu to create the first event.

Back up the configured SQLite database before deploying this version. Pending
migrations run in one transaction on application startup. Verify login,
auction categories and reports on the test site with a copy of the database
before using the version in production.

Creating a new event clears the old event's sellers, posts and transactions
and replaces the administrator account with the one entered in the form. It
keeps the configured categories and printer settings.

### Permanent artdatabas

**Administration → Artdatabas** hanterar vetenskapliga namn, synonymer,
utroparkommentarer och publika artuppgifter. En auktionspost kan matchas
automatiskt via ett entydigt vetenskapligt namn eller en synonym. Använd
**Föranmält gods → Artkoppling** för att välja en annan art eller stänga av
matchning för den enskilda posten. Kommentarerna visas i **Auktion** och
**Display → Nästa post**. Projektorvyerna visar de publika artuppgifterna för
aktuell post.

Artdatabasen skapas vid uppstart i `species.sqlite3` bredvid den konfigurerade
tillfällesdatabasen (`DATABASE`). Ange vid behov en separat absolut sökväg via
`SPECIES_DATABASE` i `config.cfg`. Programmet behöver skrivrättighet i
katalogen. Ett nytt tillfälle bevarar artdatabasen. Manuella postkopplingar
ligger i tillfällesdatabasen och gäller det tillfälle där de skapades.

Säkerhetskopiera artdatabasen separat från tillfällesdatabasen, exempelvis
med `sqlite3 /sökväg/species.sqlite3 ".backup /backup/species.sqlite3"` medan
tjänsten körs. Funktionen **Ladda ner databasen** hämtar tillfällesdatabasen.
Vid återställning, stoppa tjänsten, spara en kopia av den befintliga
artdatabasen, återställ säkerhetskopian till den konfigurerade sökvägen och
kontrollera filens ägare och rättigheter innan tjänsten startas. Om du
återställer ett pågående tillfälle med manuella artkopplingar, använd en
artdatabas från motsvarande säkerhetskopia så att art-ID:n hör ihop.
