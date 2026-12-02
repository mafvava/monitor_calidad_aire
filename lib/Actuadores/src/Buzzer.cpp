
#include <Arduino.h>
#include "Buzzer.h"

Buzzer::Buzzer(int pin) : Actuador(pin) {
}

void Buzzer::iniciar() {
    pwmConfigurado = ledcAttach(pin, 2500, 8);

    apagar();
}

void Buzzer::encender() {
    if (!pwmConfigurado) return;

    ledcWrite(pin, 128);
    estado = true;
}

void Buzzer::apagar() {
    if (pwmConfigurado) {
        ledcWrite(pin, 0);
    }

    estado = false;
}
