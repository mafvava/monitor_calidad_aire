#include <Arduino.h>
#include <math.h>

#include "configuracion.h"

#include "Sensor.h"
#include "SensorMQ135.h"
#include "SensorDHT11.h"

#include "Actuador.h"
#include "Buzzer.h"
#include "LED.h"
#include "Ventilador.h"

#include "ComunicacionSerial.h"

// ========================================================
// SENSORES (MQ-2 conectado a MQ135_PIN)
// ========================================================

SensorMQ135 sensorGases(MQ135_PIN);
SensorDHT11 sensorClima(DHT_PIN);

// ========================================================
// ACTUADORES
// ========================================================

Buzzer buzzer(BUZZER_PIN);
LED ledVerde(LED_VERDE_PIN);
LED ledRojo(LED_ROJO_PIN);
Ventilador ventilador(FAN_PIN);

// ========================================================
// COMUNICACIÓN
// ========================================================

ComunicacionSerial comunicacion;

// ========================================================
// POLIMORFISMO
// ========================================================

Sensor* sensores[] = {
    &sensorGases,
    &sensorClima
};

Actuador* actuadores[] = {
    &buzzer,
    &ledVerde,
    &ledRojo,
    &ventilador
};

// ========================================================
// VARIABLES DEL SISTEMA
// ========================================================

int umbralGases = UMBRAL_GASES_INICIAL;
const int HISTERESIS_ADC = 60;

bool modoAutomatico = true;
bool enAlerta = false;
String estadoGeneral = "NORMAL";

unsigned long tiempoAnterior = 0;

// Variables filtradas y respaldadas para máxima precisión
float gasFiltrado = -1.0f;
float ultimaTempValida = 25.0f;
float ultimaHumValida = 50.0f;

// ========================================================
// INICIALIZACIÓN
// ========================================================

void iniciarSensores() {
    analogReadResolution(12); // Asegura resolución exacta de 0 a 4095
    for (Sensor* sensor : sensores) {
        sensor->iniciar();
    }
}

void iniciarActuadores() {
    for (Actuador* actuador : actuadores) {
        actuador->iniciar();
    }

    buzzer.apagar();
    ledVerde.encender();
    ledRojo.apagar();
    ventilador.apagar();
}

// ========================================================
// ACTUALIZACIÓN Y FILTRADO DE SENSORES
// ========================================================

void actualizarSensores() {
    for (Sensor* sensor : sensores) {
        sensor->actualizar();
    }

    // Filtro EMA (alpha = 0.25) para eliminar ruido del ADC del ESP32 en MQ-2
    int lecturaCruda = constrain(sensorGases.getLectura(), 0, 4095);
    if (gasFiltrado < 0.0f) {
        gasFiltrado = (float)lecturaCruda;
    } else {
        gasFiltrado = (0.25f * lecturaCruda) + (0.75f * gasFiltrado);
    }

    // Protección contra lecturas NaN o fuera de rango del DHT11
    float t = sensorClima.getTemperatura();
    float h = sensorClima.getHumedad();

    if (!isnan(t) && t >= -40.0f && t <= 85.0f) {
        ultimaTempValida = t;
    }
    if (!isnan(h) && h >= 0.0f && h <= 100.0f) {
        ultimaHumValida = h;
    }
}

// ========================================================
// CONTROL AUTOMÁTICO CON HISTÉRESIS
// ========================================================


    
void controlarAutomatico() {
    int lecturaActual = (int)roundf(gasFiltrado);

    // Umbral para activar y desactivar la alerta
    int umbralActivacion = umbralGases;
    int umbralDesactivacion = min(4095, umbralGases + HISTERESIS_ADC);

    // En este sensor, una lectura menor indica mayor respuesta al gas
    if (!enAlerta && lecturaActual <= umbralActivacion) {
        enAlerta = true;
    }
    else if (enAlerta && lecturaActual > umbralDesactivacion) {
        enAlerta = false;
    }

    if (enAlerta) {
        estadoGeneral = "ALERTA";

        buzzer.encender();
        ledVerde.apagar();
        ledRojo.encender();
        ventilador.encender();
    }
    else {
        estadoGeneral = "NORMAL";

        buzzer.apagar();
        ledVerde.encender();
        ledRojo.apagar();
        ventilador.apagar();
    }
}


// ========================================================
// CONTROL MANUAL Y COMANDOS DE PYTHON
// ========================================================

void procesarComando(String comando) {
    comando.trim();

    if (comando == "MODE,AUTO") {
        modoAutomatico = true;
        return;
    }

    if (comando == "MODE,MANUAL") {
        modoAutomatico = false;
        enAlerta = false;
        estadoGeneral = "MANUAL";
        return;
    }

    if (comando.startsWith("THRESHOLD,")) {
        int nuevoUmbral = comando.substring(10).toInt();
        if (nuevoUmbral > 0 && nuevoUmbral <= 4095) {
            umbralGases = nuevoUmbral;
        }
        return;
    }

    if (modoAutomatico) {
        return;
    }

    if (comando == "BUZZER,1") buzzer.encender();
    else if (comando == "BUZZER,0") buzzer.apagar();
    else if (comando == "FAN,1") ventilador.encender();
    else if (comando == "FAN,0") ventilador.apagar();
    else if (comando == "LED_GREEN,1") ledVerde.encender();
    else if (comando == "LED_GREEN,0") ledVerde.apagar();
    else if (comando == "LED_RED,1") ledRojo.encender();
    else if (comando == "LED_RED,0") ledRojo.apagar();
}

void recibirComandos() {
    String comando;
    if (comunicacion.recibirComando(comando)) {
        procesarComando(comando);
    }
}

// ========================================================
// ENVÍO DE MEDICIONES A PYTHON
// ========================================================

void enviarDatos() {
    comunicacion.enviarDatos(
        (int)roundf(gasFiltrado),
        ultimaTempValida,
        ultimaHumValida,
        modoAutomatico,
        umbralGases,
        buzzer.getEstado(),
        ledVerde.getEstado(),
        ledRojo.getEstado(),
        ventilador.getEstado(),
        estadoGeneral
    );
}

// ========================================================
// SETUP Y LOOP
// ========================================================

void setup() {
    comunicacion.iniciar(VELOCIDAD_SERIAL);
    iniciarSensores();
    iniciarActuadores();
    tiempoAnterior = millis();
}

void loop() {
    recibirComandos();

    unsigned long tiempoActual = millis();

    if (tiempoActual - tiempoAnterior >= INTERVALO_LECTURA) {
        tiempoAnterior = tiempoActual;

        actualizarSensores();

        if (modoAutomatico) {
            controlarAutomatico();
        } else {
            estadoGeneral = "MANUAL";
        }

        enviarDatos();
    }
}