# RASPCAR — Robô de Esteiras Autônomo com Raspberry Pi 3B+

Sistema completo de controle direto via **Raspberry Pi 3B+** (sem ESP32), com **Ponte H L298N**, **Sensor Ultrassônico HC-SR04**, **Webcam USB**, **Visão Computacional (YOLOv4-tiny + OpenCV)** e **Painel Web em tempo real** para celular e PC.

## Instalação em 1 Comando no Raspberry Pi 3B+

No terminal do seu Raspberry Pi, rode apenas:

```bash
curl -sSL https://raw.githubusercontent.com/3damatta/RASP_CAR_HOBBIE/main/install_rpi.sh | bash
```

Esse comando faz tudo automaticamente:
1. Instala `git`, `python3`, `python3-opencv` e `python3-gpiozero` (sem precisar compilar OpenCV).
2. Clona o repositório em `~/RASP_CAR_HOBBIE` e cria o ambiente virtual `.venv`.
3. Baixa o modelo `YOLOv4-tiny` (80 classes COCO).
4. Configura e inicia o serviço `raspcar.service` + **Modo Wi-Fi Híbrido** (`raspcar-wifi.service`) no boot.

### Como funciona o Modo Wi-Fi Híbrido
- **Em casa (Wi-Fi conhecido):** ao ligar, o Raspberry Pi tenta conectar por até 20 segundos em qualquer Wi-Fi cadastrado. Se conectar, acesse `http://<IP_DO_RASP>:5000` (ou `http://raspberrypi.local:5000`) com internet ativa (Telegram funcionando).
- **Fora de casa (sem Wi-Fi conhecido):** se não achar rede em 20 segundos, o Rasp cria automaticamente a rede Wi-Fi **`RASPCAR_WIFI`** (senha padrão **`raspcar123`**, editável no `.env`). Basta conectar seu celular nela e abrir **`http://10.42.0.1:5000`**.

### Como informar ao Raspberry Pi qual Wi-Fi usar
Você pode cadastrar uma ou várias redes Wi-Fi de forma super simples:
1. **Direto pelo navegador (página `/wifi`):** clique no botão **📶 Configurar Wi-Fi** no topo do painel (ou acesse `http://10.42.0.1:5000/wifi` quando estiver conectado na rede `RASPCAR_WIFI`), clique em **Buscar Redes**, escolha o Wi-Fi, digite a senha, salve e clique em **Reiniciar Raspberry Pi**.
2. **Ao gravar o cartão SD:** no **Raspberry Pi Imager**, clique em *Editar Configurações* e preencha o nome (SSID) e a senha do seu Wi-Fi.
3. **Pelo terminal/SSH do Rasp:**
   ```bash
   bash ~/RASP_CAR_HOBBIE/scripts/add_wifi.sh "NOME_DO_WIFI" "SENHA_DO_WIFI"
   ```

---

## Funcionalidades
- **Painel Web em Tempo Real:** vídeo ao vivo (MJPEG), controle manual touch/teclado (`WASD`/setas) e troca de modo com 1 clique.
- **Identificação de Objetos e Pessoas:** reconhece 80 classes COCO (pessoas, pets, garrafas, cadeiras, copos, mochilas, etc.) via `YOLOv4-tiny` em OpenCV DNN.
- **Modo Follow-Me:** detecta uma pessoa e gira/avança as esteiras para segui-la mantendo distância segura.
- **Busca Ativa de Alvos:** escolhe um objeto no painel (ex: garrafa, pessoa, cadeira), explora o ambiente desviando de obstáculos e para na frente do alvo tirando foto.
- **Modo Sentinela / Patrulha:** detecta movimento, salva fotos na galeria do painel web e opcionalmente envia alertas com foto para o **Telegram**.
- **Modo Simulado no PC:** roda direto no Windows/Linux/Mac mesmo sem Raspberry Pi ou webcam, permitindo testar toda a lógica antes de subir no robô.

---

## Esquema de Ligação (GPIO BCM do Raspberry Pi 3B+)

![Esquema de Ligação Elétrica RASPCAR](docs/esquema_eletrico.jpg)

### 1. Ponte H L298N (Remova os jumpers de ENA e ENB!)
| Pino L298N | GPIO (BCM) | Pino Físico (Header 40 pinos) | Função |
| :--- | :---: | :---: | :--- |
| `IN1` | GPIO 17 | Pino 11 | Motor Esquerdo (sentido A) |
| `IN2` | GPIO 27 | Pino 13 | Motor Esquerdo (sentido B) |
| `ENA` | GPIO 12 | Pino 32 | Motor Esquerdo (PWM velocidade) |
| `IN3` | GPIO 22 | Pino 15 | Motor Direito (sentido A) |
| `IN4` | GPIO 23 | Pino 16 | Motor Direito (sentido B) |
| `ENB` | GPIO 13 | Pino 33 | Motor Direito (PWM velocidade) |
| `GND` | GND | Pino 6 (ou 9/14) | **GND comum** entre bateria dos motores e Rasp |

> **Importante sobre alimentação:**
> - Alimente os motores na entrada `+12V / VMS` da L298N com a bateria do robô (ex: 2S/3S LiPo ou 6-8 pilhas AA).
> - Alimente o **Raspberry Pi 3B+** com uma fonte **5V / 2.5A estável** (power bank dedicado ou conversor Buck step-down separado).
> - **Ligue o GND da L298N ao GND do Raspberry Pi**, caso contrário os sinais GPIO não funcionam.

### 2. Sensor Ultrassônico HC-SR04
| Pino HC-SR04 | Conexão no Raspberry Pi | Pino Físico |
| :--- | :--- | :---: |
| `VCC` | `5V` | Pino 2 ou 4 |
| `GND` | `GND` | Pino 6 ou 14 |
| `TRIG` | `GPIO 24` | Pino 18 |
| `ECHO` | `GPIO 25` (**COM DIVISOR DE TENSÃO!**) | Pino 22 |

> ⚠️ **ATENÇÃO — PROTEÇÃO DA GPIO:**
> O pino `ECHO` do HC-SR04 envia **5V**, mas o Raspberry Pi aceita no máximo **3.3V** nos pinos GPIO!
> Monte um divisor de tensão simples com 2 resistores:
> ```text
> HC-SR04 ECHO ──[ 1kΩ ]──┬──> GPIO 25 (Pino 22)
>                         │
>                      [ 2kΩ ]
>                         │
>                        GND
> ```

---

## Como Instalar e Rodar

### 1. Instalar dependências
No **Raspberry Pi 3B+** (Raspberry Pi OS):
```bash
sudo apt update
sudo apt install -y python3-pip python3-opencv python3-gpiozero
pip install -r requirements.txt --break-system-packages
```

No **PC (Windows/Linux)** para testar em modo simulado:
```bash
pip install -r requirements.txt
```

### 2. Baixar o modelo de IA (80 objetos — ~23 MB)
```bash
python download_models.py
```
*(Sem este passo, o sistema ainda funciona usando o detector básico de pessoas do OpenCV.)*

### 3. (Opcional) Configurar alertas no Telegram
Copie `.env.example` para `.env` e preencha:
```env
TELEGRAM_BOT_TOKEN=seu_token_do_botfather
TELEGRAM_CHAT_ID=seu_chat_id
```

### 4. Iniciar o RASPCAR
```bash
python app.py
```
Abra no navegador do celular ou PC:
* No PC local: `http://localhost:5000`
* No Raspberry Pi (pelo celular na mesma rede Wi-Fi): `http://<IP_DO_RASPBERRY>:5000`

---

## Dicas de Ajuste Fino (`config.py`)
* **Se uma esteira andar ao contrário:** inverta os dois fios daquele motor na L298N (ou troque `IN1`/`IN2` no `config.py`).
* **Se o robô puxar para um lado:** ajuste `LEFT_MOTOR_TRIM` ou `RIGHT_MOTOR_TRIM` (ex: `0.90`).
* **Se o vídeo ficar lento no Pi 3B+:** aumente `DETECTION_EVERY_N_FRAMES` (ex: de `3` para `5`) ou reduza `FRAME_WIDTH`/`FRAME_HEIGHT` para `320x240`.
