# JARVIS Project 16 · Smart Home Controller

## Milestone 1 · Локал MQTT ба туршилтын мэдрэгч

Туршилтын мэдрэгч температур, чийгшил, хэмжсэн UTC цагаа MQTT-ээр илгээнэ. Локал broker нь сүүлчийн утгыг хадгалж, монитор нь сүүлд холбогдсон үед ч түүнийг уншина. CLI нь зөв өгөгдлийг JSON мөрөөр харуулж, алдаатай мессежийг тайлбартай алгасана.

Python 3.11–3.13 ашиглана. Төслийн хавтсаас орчноо бэлтгэнэ.

~~~bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
~~~

### Турших

Эхний терминалд broker асаана.

~~~bash
.venv/bin/python -m app.cli broker
~~~

Хоёр дахь терминалд нэг мэдрэгчийн утгыг илгээгээд уншина.

~~~bash
.venv/bin/python -m app.cli simulate --sensor living_room --temperature 22.5 --humidity 45
.venv/bin/python -m app.cli monitor --sensor living_room
~~~

Монитор **retained: true** харуулбал broker-т өмнө нь хадгалагдсан сүүлчийн утгыг авсан гэсэн үг. Шинээр ирэх утгуудыг харахдаа монитороо **--count 3 --timeout 20** сонголттой ажиллуулаад өөр терминалаас **simulate --count 3 --interval 2** ажиллуулна. **--sensor**-гүй монитор нь бүх туршилтын мэдрэгчийн topic-ийг захиална.

### MQTT өгөгдөл

- **Topic** нь **jarvis/sensors/<sensor_id>/state**. Жишээ нь **jarvis/sensors/living_room/state**.
- **Payload** дотор хувилбар, мэдрэгчийн ID, UTC цаг, °C температур, хувиар илэрхийлсэн чийгшил болон **simulated** талбар байна.
- Илгээгч MQTT QoS 1 баталгаа ирсний дараа үр дүнг хэвлэнэ. **retained** төлөв broker ажиллах хугацаанд хадгалагдана.
- Туршилтын broker **127.0.0.1:1883** дээр сонсоно. Өөр порт хэрэглэвэл гурван команддаа **--port**-оор ижил утга өгнө. Broker-ийг **Ctrl+C**-ээр зогсооно.

[Paho MQTT клиент](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html) · [aMQTT broker тохиргоо](https://amqtt.readthedocs.io/en/v0.11.3/references/broker_config/)

~~~bash
.venv/bin/python -m unittest discover -s tests -v
~~~

## Milestone 2 · Raspberry Pi ба SHT31

Энэ шатанд **Sensirion SHT31** I²C температур, чийгшлийн мэдрэгчийг дэмжинэ. Raspberry Pi OS дээр I²C интерфэйсийг идэвхжүүлээд, мэдрэгчийн модулийн pinout-ын дагуу холбоно. CLI анхдагчаар **/dev/i2c-1**, **0x44** хаягийг ашиглана. **--bus** болон **--address 0x45**-аар өөрчилж болно. [Raspberry Pi-ийн I²C тохиргоо](https://www.raspberrypi.com/documentation/computers/configuration.html) · [Sensirion SHT3x мэдээллийн хуудас](https://sensirion.com/media/documents/213E6A3B/63A5A569/Datasheet_SHT3x_DIS.pdf)

Pi дээр төслөө суулгаад доорх командуудыг тусдаа терминалаас ажиллуулна. Broker нь тухайн Pi-ийн **127.0.0.1** дээр сонсоно.

~~~bash
.venv/bin/python -m app.cli broker
.venv/bin/python -m app.cli sht31 --sensor pi_room --interval 5
.venv/bin/python -m app.cli watch --sensor pi_room --stale-after 15
~~~

**sht31**-д **--count 1** өгвөл нэг оролдлого хийнэ. **watch**-ийг **--duration 30** гэх мэтээр хугацаатай ажиллуулж болно. Бодит уншилт туршилтын мэдрэгчтэй ижил **jarvis/sensors/<sensor_id>/state** topic, **simulated: false** болон хэмжсэн UTC цагтай.

- **measurement** нь утга, мэдрэгчийн ID, UTC цаг, **age_seconds** болон **freshness** төлөвийг харуулна. **--stale-after** босго давсан үед **stale**, цаг зөрвөл **clock_skew** гарна.
- **availability** нь **online**, **sensor_unavailable**, **publisher_offline** төлөвийг тусдаа MQTT topic-оор дамжуулна. I²C зам олдохгүй, эрх дутуу эсвэл CRC буруу зэрэг шалтгааныг ялгана. MQTT Last Will-ийн хувьд монитор хүлээн авсан цагаа харуулна.
- **broker** үйл явдал нь холбогдсон, анх холбогдох боломжгүй, ажиллаж байхдаа тасарсан төлөвийг ялгана. **sht31** нь broker тасрахад тохируулсан давтамжаар дахин холбогдохыг оролдоно. Хэмжилт хуучирсан үед хамгийн сүүлд хадгалсан UTC цаг нь хэвээр харагдана.

## Milestone 3 · Home Assistant

**ha-discover** нь сонгосон мэдрэгчийн хоёр MQTT sensor entity-г Home Assistant-ийн **homeassistant** discovery prefix-д бүртгэнэ. **ha-dashboard** нь тухайн entity ID-тай YAML dashboard үүсгэнэ. [Home Assistant MQTT тохиргоо](https://www.home-assistant.io/integrations/mqtt/) · [MQTT sensor](https://www.home-assistant.io/integrations/sensor.mqtt/)

### Гэрийн сүлжээний broker

Аутентификацтай Mosquitto брокерт JARVIS болон Home Assistant-д тусдаа хэрэглэгч ашиглана. Жишээ тохиргоо, эрхийн жагсаалт **home_assistant** хавтаст байна. Mosquitto байгаа Pi эсвэл Linux компьютерийн төслийн үндсэн хавтсаас бэлтгэнэ.

~~~bash
mkdir -p .mqtt/data
chmod 700 .mqtt
cp home_assistant/mosquitto.conf.example .mqtt/mosquitto.conf
cp home_assistant/mosquitto.acl .mqtt/acl
~~~

Анх нууц үгийн файл үүсгэхдээ **mosquitto_passwd -c .mqtt/users jarvis** ажиллуулна. Дараа нь Home Assistant хэрэглэгчийг **mosquitto_passwd .mqtt/users homeassistant**-аар нэмнэ. **-c** сонголт файл анх үүсгэхэд хэрэглэгдэнэ.

**.mqtt/mosquitto.conf** дотор **listener**-ийн IP-г broker ажиллаж буй компьютерийн LAN IP-гаар солино. Тохиргоо **allow_anonymous false**, тусдаа эрхийн жагсаалт, дискний **persistence** ашигладаг. Төслийн үндсэн хавтсаас **mosquitto -c .mqtt/mosquitto.conf** ажиллуулна. Хэрэв одоо ашиглаж буй broker байгаа бол түүн дээрээ жишээний хэрэглэгч, topic эрх, хадгалалтыг тохируулж болно. [Mosquitto broker тохиргоо](https://www.mosquitto.org/man/mosquitto-conf-5.html)

### Мэдрэгч бүртгэх, dashboard нээх

Home Assistant-ийн **Settings → Devices & services → Add integration → MQTT** хэсэгт broker-ийн LAN хаяг, порт, **homeassistant** хэрэглэгчийн нэвтрэх мэдээллийг өгнө. JARVIS терминалд **JARVIS_MQTT_USERNAME**, **JARVIS_MQTT_PASSWORD**-аар JARVIS хэрэглэгчийн мэдээллийг өгнө. Доорх **BROKER_IP**-г broker-ийн бодит хаягаар солино.

~~~bash
export JARVIS_MQTT_USERNAME=jarvis
read -rs JARVIS_MQTT_PASSWORD
export JARVIS_MQTT_PASSWORD
.venv/bin/python -m app.cli ha-discover --host BROKER_IP --sensor pi_room --name "Зочны өрөө"
.venv/bin/python -m app.cli sht31 --host BROKER_IP --sensor pi_room --interval 5
~~~

Broker TLS ашигладаг бол командуудад тухайн CA сертификатын **--ca-file** зам болон TLS портыг өгнө. Мэдрэгчгүй үед **sht31**-ийн оронд **simulate --host BROKER_IP --sensor pi_room --count 3**-аар жишээ утгууд илгээж болно. **ha-discover --preview** нь илгээх тохиргоог JSON-оор харуулна.

Дараах командаар сонгосон мэдрэгчийн dashboard YAML-ийг үүсгэнэ. Үүссэн YAML-ийг Home Assistant-ийн шинэ dashboard-ийн **Raw configuration editor**-т оруулна. Өмнө нь ижил entity ID бүртгэгдсэн бол Home Assistant-ийн өгсөн ID-г dashboard дээр тааруулна.

~~~bash
.venv/bin/python -m app.cli ha-dashboard --sensor pi_room --name "Зочны өрөө" > /tmp/jarvis-dashboard.yaml
~~~

Discovery, хамгийн сүүлийн хэмжилт, availability нь retained мессежээр хадгалагдана. Mosquitto-ийн persistence тохиргоотой үед broker дахин асахад эдгээр нь сэргээгдэнэ. **--expire-after** нь өгөгдөл хуучрах хугацаа, анхдагч нь 30 секунд. Байнгын уншилтын **--interval**-ийг үүнээс богино сонгоно. Хугацаа хэтэрсэн хадгалсан утгыг entity-ийн шинэ хэмжилт гэж харуулахгүй.

## Milestone 4 · Баталгаажуулсан туршилтын гэрэл

Эхлээд локал туршилтаар шалгана. Төслийн үндсэн хавтсаас доорх гурван командыг тус тусын терминалд ажиллуулна. Хэрэв локал broker аль хэдийн ажиллаж байгаа бол эхний командыг алгасна.

~~~bash
.venv/bin/python -m app.cli broker
.venv/bin/python -m app.cli light-device --device test_light --initial-state off
.venv/bin/python -m app.cli light-control --device test_light --name "Туршилтын гэрэл" --state on
~~~

**light-control** төхөөрөмжөөс одоогийн төлөвийг шууд асууна. **proposed** мөрөнд төхөөрөмжийн нэр, одоогийн болон хүссэн төлөв, саналын ID гарна. Терминалд **yes** гэж бичвэл команд илгээнэ. Бусад хариу эсвэл оролтыг хаахад **cancelled** төлөв гарна. Гэрэл хүссэн төлөвт байвал **already_in_state** гарна.

- **applied** нь тухайн саналын ID-тай хариугаар төхөөрөмж хүссэн төлөвөө баталсныг илтгэнэ. Мөрөнд төхөөрөмжийн бодит төлөв, UTC цаг гарна.
- **conflict** нь батлах хооронд төхөөрөмжийн төлөв өөрчлөгдсөнийг илтгэнэ. Дахин ажиллуулж шинэ санал харна.
- **state_timeout** нь санал гаргахаас өмнө төлөв авч чадаагүйг, **confirmation_timeout** нь команд илгээсний дараа тохирох хариу ирээгүйг илтгэнэ. Сүүлийн тохиолдолд үр дүн тодорхойгүй тул командыг автоматаар давтахгүй. **mqtt_error** гарвал холболт эсвэл MQTT баталгааны шалтгаан гарна. **--timeout 3** гэж өгвөл сүлжээний шат бүрийн хүлээлтийн хязгаар гурван секунд болно.

### Гэрийн broker болон MQTT төхөөрөмж

Бэлэн ACL жишээ нь **test_light**-д зориулсан **jarvis_light_controller**, **jarvis_light_device** гэсэн тусдаа хэрэглэгчтэй. Mosquitto-д эдгээрийг **mosquitto_passwd .mqtt/users ХЭРЭГЛЭГЧ** командаар нэмж, жишээ ACL-ийн холбогдох мөрүүдийг broker-ийн эрхэд оруулна. Өөр төхөөрөмжийн ID сонговол ACL дэх **test_light** утгыг мөн тааруулна. Хоёр талд тус тусын MQTT хэрэглэгч, нууц үгийг Milestone 3-ын орчны хувьсагчаар өгч, **--host**, шаардлагатай үед **--port**, **--ca-file** ашиглана.

Бодит туршилтын гэрлийн MQTT адаптер дараах протоколыг хэрэгжүүлнэ. **light-device** нь уг протоколын симулятор.

| Topic | JSON талбар ба үйлдэл |
| --- | --- |
| `jarvis/lights/<id>/get` | `schema: 1`, `device_id`, `request_id` хүлээн авч төхөөрөмжийн одоогийн төлөвийг уншина. |
| `jarvis/lights/<id>/set` | Ижил үндсэн талбар дээр `expected_state`, `state` нь `on` эсвэл `off`. Төхөөрөмж одоогийн төлөвийг шалгаж, таарсан үед л хүссэн төлөвийг хэрэгжүүлнэ. |
| `jarvis/lights/<id>/state` | Ижил үндсэн талбар, уншиж баталсан `state`, UTC ISO 8601 `observed_at`, `status`. Уншилтад `observed`, өөрчлөлт хэрэгжсэн бол `applied`, өмнөх төлөв зөрвөл `conflict` буцаана. |

Хүсэлт, хариуг QoS 1, retain унтраалттай илгээнэ. **request_id** нь зураасгүй жижиг үсгээр бичсэн UUID. Төхөөрөмж нэг **request_id**-тай командыг дахин авбал өмнө нь гаргасан хариугаа буцаана. Адаптер **applied** төлөвийг төхөөрөмжөөс уншсан төлөвтэй хамт илгээнэ.

## Milestone 5 · JARVIS Desktop

Desktop-ийн **Ухаалаг гэр** цонхонд `pi_room` мэдрэгч, `test_light` гэрэл анхдагчаар сонгогдоно. Туршихдаа төслийн үндсэн хавтсаас тусдаа терминалуудад broker, гэрлийн симулятор, температур чийгшлийн симуляторыг ажиллуулна.

~~~bash
.venv/bin/python -m app.cli broker
.venv/bin/python -m app.cli light-device --device test_light
.venv/bin/python -m app.cli simulate --sensor pi_room --count 100 --interval 5
~~~

Дараа нь **JARVISDesktopInterface** хавтсаас `python3 -m app.main` ажиллуулаад **Ухаалаг гэр** цонхыг нээнэ. Гэрлийг дангаар нь уншихад `light-status --device test_light` командыг ашиглаж болно. Гэрийн broker-ийн хаяг, TLS болон тусдаа хэрэглэгчдийг Desktop-ийн ажиллуулах орчинд тохируулна. [Desktop тохиргоо](../JARVISDesktopInterface/README.md#ухаалаг-гэр)

### Хэрэглээний туршилт

Tkinter цонх, локал MQTT broker болон симулятортой нэг туршилтаар анхны мэдээлэл 0.76 секундэд, дараагийн хэмжилт 2.67 секундэд харагдсан. Батлах товч дарснаас гэрлийн төлөв батлагдах хүртэл 0.13 секунд, төхөөрөмж салгасны дараах баталгааны хүлээлт 2.03 секунд байв. Мэдрэгч болон broker салсан үед сүүлийн температур, хэмжилтийн цаг цонхонд хадгалагдсан. Эдгээр хугацаа нь тухайн локал туршилтын хэмжилт.

[Дараагийн milestone-ууд](MILESTONES.md)
