import serial

class ComunicacionSerial:
    def __init__(self):
        self.ser = None

    def conectar(self, puerto, baudios=115200):
        try:
            self.ser = serial.Serial(puerto, baudios, timeout=0.1)
            return True
        except Exception as e:
            print(f"Error al conectar: {e}")
            return False

    def desconectar(self):
        if self.ser and self.ser.is_open:
            self.ser.close()

    def enviar(self, comando):
        if self.ser and self.ser.is_open:
            try:
                self.ser.write((comando + "\n").encode("utf-8"))
                return True
            except Exception:
                return False
        return False

    def recibir(self):
        if self.ser and self.ser.is_open and self.ser.in_waiting > 0:
            try:
                return self.ser.read(self.ser.in_waiting).decode("utf-8", errors="ignore")
            except Exception:
                return ""
        return ""