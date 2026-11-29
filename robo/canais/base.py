class CanalErro(Exception):
    def __init__(self, msg, repetir=True, espera=0):
        super().__init__(msg)
        self.repetir = repetir   # False = erro permanente (ex.: bot removido do grupo)
        self.espera = espera     # segundos sugeridos pela API antes de tentar de novo
