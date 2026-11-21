CREAR = 'crear'
EDITAR = 'editar'
BORRAR = 'borrar'
VER_REPORTES = 'ver_reportes'

NOMBRES_PERMISOS = {
    CREAR: 'Crear',
    EDITAR: 'Editar',
    BORRAR: 'Borrar',
    VER_REPORTES: 'Ver reportes',
}

ROL_SUPERADMIN = 'SuperAdmin'
ROL_AUDITOR = 'Auditor'
ROL_MESERO = 'Mesero'

PERMISOS_POR_ROL_BASE = {
    ROL_SUPERADMIN: [CREAR, EDITAR, BORRAR, VER_REPORTES],
    ROL_AUDITOR: [],
    ROL_MESERO: [CREAR, EDITAR, BORRAR, VER_REPORTES],
}
