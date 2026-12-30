/**
 * Catálogo Oficial del Organigrama del Gobierno Autónomo Municipal de El Alto (GAMEA 2026)
 * Estructurado jerárquicamente en 3 niveles:
 * Nivel 1: Secretaría Municipal / Despacho Alcalde
 * Nivel 2: Dirección Institucional
 * Nivel 3: Unidades Organizacionales
 *
 * Fuente: extras/Organigrama.pdf (aprobado con D.M. N° 200). Copia de backend/data/organigrama.json:
 * ambos deben coincidir (lo verifica backend/tests/test_organigrama.py).
 * Las unidades que dependen directamente de una secretaría figuran bajo una entrada con su mismo nombre.
 */

export interface DireccionOrganica {
  nombre: string;
  unidades: string[];
}

export interface SecretariaOrganica {
  nombre: string;
  direcciones: DireccionOrganica[];
}

export const ESTRUCTURA_ORGANICA_GAMEA: SecretariaOrganica[] = [
  {
    nombre: 'Despacho Alcalde',
    direcciones: [
      {
        nombre: 'Despacho Alcalde',
        unidades: [
          'Unidad de Transparencia y Lucha Contra la Corrupción',
          'Unidad Sumariante',
          'Unidad de Auditoria Interna',
          'Unidad de Relaciones Públicas y Protocolo',
          'Unidad de Gestión Social',
        ],
      },
      {
        nombre: 'Dirección General de Asesoría Legal',
        unidades: [
          'Unidad de Asuntos Jurisdiccionales',
          'Unidad de Normas Municipales y Asuntos Administrativos',
          'Unidad de Defensa y Regularización de Bienes de Dominio Municipal',
          'Unidad de Límites',
        ],
      },
      {
        nombre: 'Dirección de Planificación',
        unidades: [
          'Unidad de Programación de Operaciones',
          'Unidad de Inversión Pública y Seguimiento',
          'Unidad de Desarrollo Organizacional',
          'Unidad de Planificación Estratégica',
          'Unidad de Ordenamiento Territorial',
        ],
      },
      {
        nombre: 'Dirección de Comunicación',
        unidades: [
          'Unidad de Imagen Corporativa',
          'Unidad de Prensa',
          'Unidad de Comunicación Digital',
        ],
      },
      {
        nombre: 'Dirección de Relaciones Internacionales',
        unidades: [],
      },
    ],
  },
  {
    nombre: 'Secretaría Municipal de Gestión Institucional',
    direcciones: [
      {
        nombre: 'Dirección de Atención Ciudadana',
        unidades: [
          'Unidad de Archivo Central',
          'Unidad de Coordinación con Sub Alcaldías',
          'Unidad de Prevención de Conflictos',
          'Unidad de Sistema Único de Trámites',
        ],
      },
      {
        nombre: 'Dirección de Alumbrado Público',
        unidades: [
          'Unidad Operativa de Alumbrado Público',
          'Unidad de Programas y Proyectos de Alumbrado Público',
        ],
      },
      {
        nombre: 'Terminal Metropolitana El Alto',
        unidades: [],
      },
    ],
  },
  {
    nombre: 'Secretaría Municipal de Administración y Finanzas',
    direcciones: [
      {
        nombre: 'Dirección del Tesoro Municipal',
        unidades: [
          'Unidad de Tesorería',
          'Unidad de Presupuesto',
          'Unidad de Contabilidad',
          'Unidad de Crédito Público y Gestión de Financiamiento',
        ],
      },
      {
        nombre: 'Dirección de Talento Humano',
        unidades: [
          'Unidad de Registro',
          'Unidad de Asesoría Legal DTH',
          'Unidad de Planillas y Control',
          'Unidad de Selección y Contratación',
          'Unidad de Capacitación y Evaluación',
        ],
      },
      {
        nombre: 'Dirección de Administración Tributaria Municipal',
        unidades: [
          'Unidad de Ingresos y Control Tributario',
          'Unidad de Asesoría Jurídica y Cobranza Coactiva',
          'Unidad de Fiscalización y Recaudaciones',
        ],
      },
      {
        nombre: 'Dirección de Contrataciones',
        unidades: [
          'Unidad de Adquisiciones y Contrataciones Menores',
          'Unidad de Licitaciones',
          'Unidad Jurídica de Contrataciones',
        ],
      },
      {
        nombre: 'Dirección Administrativa',
        unidades: [
          'Unidad de Activos Fijos',
          'Unidad de Servicios Generales y Mantenimiento',
          'Unidad de Almacenes',
          'Unidad de Administración de Sistemas de Información',
        ],
      },
    ],
  },
  {
    nombre: 'Secretaría Municipal de Movilidad Urbana',
    direcciones: [
      {
        nombre: 'Secretaría Municipal de Movilidad Urbana',
        unidades: [
          'Unidad de Planificación de la Movilidad Urbana Sostenible',
        ],
      },
      {
        nombre: 'Dirección de Regulación de la Movilidad Urbana',
        unidades: [
          'Unidad de Señalización y Semaforización',
          'Unidad de Regulación del Transporte',
          'Unidad Guardia Municipal de Transporte',
        ],
      },
    ],
  },
  {
    nombre: 'Secretaría Municipal de Educación y Cultura',
    direcciones: [
      {
        nombre: 'Dirección de Cultura',
        unidades: [
          'Unidad de Fomento a Iniciativas Artísticas y Culturales',
          'Escuela Municipal de Artes',
          'Unidad de Administración de Espacios Culturales',
        ],
      },
      {
        nombre: 'Dirección de Atención Servicios de Educación',
        unidades: [
          'Unidad de Programas Educativos',
          'Unidad de la Juventud',
        ],
      },
      {
        nombre: 'Dirección de Adm. y Mejora de la Infraestructura y Equipamiento Educativo',
        unidades: [
          'Unidad de Mejora de la Infraestructura y Equipamiento Educativo',
          'Unidad de Regularización Bienes Inmuebles Sector de Educación',
        ],
      },
    ],
  },
  {
    nombre: 'Secretaría Municipal de Desarrollo Humano y Social Integral',
    direcciones: [
      {
        nombre: 'Dirección de Niñez Género y Atención Social',
        unidades: [
          'Unidad de la Infancia Niñez y Adolescencia',
          'Unidad de la Mujer',
          'Unidad de Atención Integral a la Familia',
          'Unidad de Poblaciones Diversas',
        ],
      },
      {
        nombre: 'Dirección de Desarrollo Integral',
        unidades: [
          'Unidad de Adultos Mayores',
          'Unidad de Atención a Personas con Discapacidad',
        ],
      },
      {
        nombre: 'Dirección de Deportes',
        unidades: [
          'Unidad de Infraestructura',
          'Unidad de Fortalecimiento Deportivo',
        ],
      },
    ],
  },
  {
    nombre: 'Secretaría Municipal de Seguridad Ciudadana',
    direcciones: [
      {
        nombre: 'Dirección de Seguridad Pública, Programas de Seguridad Ciudadana y Soluciones Tecnológicas',
        unidades: [
          'Intendencia, Guardia y Banda Municipal',
          'Unidad del Observatorio Municipal',
          'Unidad de Programas de Seguridad Ciudadana y Soluciones Tecnológicas',
        ],
      },
      {
        nombre: 'Dirección de Ferias y Mercados',
        unidades: [
          'Unidad de Ferias',
          'Unidad de Mercados',
        ],
      },
    ],
  },
  {
    nombre: 'Secretaría Municipal de Salud',
    direcciones: [
      {
        nombre: 'Secretaría Municipal de Salud',
        unidades: [
          'Unidad de Planificación Municipal en Salud',
          'Unidad Técnica de Administración del S.U.S.',
        ],
      },
      {
        nombre: 'Dirección de Gestión en Salud',
        unidades: [
          'Unidad de Programas y Proyectos',
          'Unidad de Promoción y Prevención',
          'Unidad de Epidemiología',
        ],
      },
      {
        nombre: 'Dirección de Establecimientos de Salud de Primer Nivel',
        unidades: [
          'Red de Salud Municipal Corea',
          'Red de Salud Municipal Los Andes',
          'Red de Salud Municipal Holandés',
          'Red de Salud Municipal Lotes y Servicios',
          'Red de Salud Municipal Senkata',
        ],
      },
      {
        nombre: 'Dirección de Gestión Servicios de Salud Nivel Desconcentrado',
        unidades: [
          'Hospital Municipal Modelo Corea',
          'Hospital Municipal Boliviano Holandés',
          'Hospital Municipal Los Andes',
          'Hospital Municipal Modelo Boliviano Japonés',
          'Hospital Municipal Qullañ Uta',
          'Laboratorio Industrial de Oxígeno Medicinal GAMEA',
        ],
      },
    ],
  },
  {
    nombre: 'Secretaría Municipal de Infraestructura Pública',
    direcciones: [
      {
        nombre: 'Dirección de Proyectos Municipales',
        unidades: [
          'Unidad de Proyectos Municipales',
          'Unidad de Proyectos Estratégicos',
        ],
      },
      {
        nombre: 'Dirección de Fiscalización de Obras',
        unidades: [
          'Unidad de Fiscalización de Proyectos Estratégicos',
          'Unidad de Fiscalización de Proyectos Municipales',
        ],
      },
      {
        nombre: 'Dirección de Supervisión de Obras',
        unidades: [
          'Unidad de Supervisión de Obras Estratégicas',
          'Unidad de Supervisión de Obras Municipales',
          'Unidad de Cierre de Proyectos',
        ],
      },
      {
        nombre: 'Dirección de Obras Municipales',
        unidades: [
          'Unidad de Infraestructura Municipal',
          'Unidad de Infraestructura Vial',
          'Unidad de Pavimentos',
          'Unidad de Mantenimiento y Bacheo',
          'Unidad de Administración de Maquinarias',
        ],
      },
      {
        nombre: 'Dirección de Administración Territorial y Catastro',
        unidades: [
          'Unidad de Catastro Municipal y Cartografía',
          'Unidad de Administración Territorial',
          'Unidad de Vialidad',
          'Unidad Jurídica de Administración Territorial',
        ],
      },
    ],
  },
  {
    nombre: 'Secretaría Municipal de Agua Saneamiento, Gestión Ambiental y Riesgos',
    direcciones: [
      {
        nombre: 'Dirección de Saneamiento Básico, Recursos Hídricos y Control Ambiental',
        unidades: [
          'Unidad de Recursos Hídricos y Drenaje Pluvial',
          'Unidad de Saneamiento Básico',
          'Unidad de Control y Monitoreo Ambiental',
          'Unidad de Prevención y Calidad Ambiental',
        ],
      },
      {
        nombre: 'Dirección de Gestión Integral de Residuos',
        unidades: [
          'Unidad de Gestión de Residuos',
          'Unidad de Seguimiento y Control',
        ],
      },
      {
        nombre: 'Dirección de Gestión de Riesgos',
        unidades: [
          'Unidad de Prevención de Riesgos',
          'Centro de Operaciones de Emergencia',
        ],
      },
      {
        nombre: 'Dirección de Forestación y Áreas Protegidas',
        unidades: [
          'Unidad de Áreas Verdes, Protegidas y Bofedales',
          'Unidad de Forestación',
        ],
      },
    ],
  },
  {
    nombre: 'Secretaría Municipal de Desarrollo Económico',
    direcciones: [
      {
        nombre: 'Dirección de Desarrollo Productivo de Pequeñas y Medianas Empresas',
        unidades: [
          'Unidad de Competitividad y Productividad',
          'Unidad de Innovación y Emprendimiento',
          'Unidad de Turismo',
        ],
      },
      {
        nombre: 'Dirección de Desarrollo Productivo Artesanal',
        unidades: [
          'Unidad de Promoción Artesanal',
          'Unidad de Desarrollo Productivo Artesanal',
        ],
      },
      {
        nombre: 'Dirección de Agropecuaria y Seguridad Alimentaria',
        unidades: [
          'Unidad de Fortalecimiento Agropecuario',
          'Unidad de Gestión de Proyectos Agropecuarios',
        ],
      },
      {
        nombre: 'Dirección de Servicios Municipales e Iniciativas Económicas',
        unidades: [
          'Unidad de Administración de Servicios Municipales',
          'Unidad de Iniciativas Económicas',
        ],
      },
      {
        nombre: 'Dirección Municipal de Transporte Público – Bus Municipal',
        unidades: [
          'Unidad de Operaciones',
          'Unidad de Mantenimiento',
          'Unidad de Administración y Recaudo',
        ],
      },
    ],
  },
  {
    nombre: 'Subalcaldías',
    direcciones: [
      {
        nombre: 'Subalcaldía Distrito Municipal 1',
        unidades: [
          'Asesoría Jurídica',
          'Unidad de Finanzas y Administración',
          'Unidad de Infraestructura Pública',
          'Unidad de Desarrollo Humano',
        ],
      },
      {
        nombre: 'Subalcaldía Distrito Municipal 2',
        unidades: [
          'Asesoría Jurídica',
          'Unidad de Finanzas y Administración',
          'Unidad de Infraestructura Pública',
          'Unidad de Desarrollo Humano',
        ],
      },
      {
        nombre: 'Subalcaldía Distrito Municipal 3',
        unidades: [
          'Asesoría Jurídica',
          'Unidad de Finanzas y Administración',
          'Unidad de Infraestructura Pública',
          'Unidad de Desarrollo Humano',
        ],
      },
      {
        nombre: 'Subalcaldía Distrito Municipal 4',
        unidades: [
          'Asesoría Jurídica',
          'Unidad de Finanzas y Administración',
          'Unidad de Infraestructura Pública',
          'Unidad de Desarrollo Humano',
        ],
      },
      {
        nombre: 'Subalcaldía Distrito Municipal 5',
        unidades: [
          'Asesoría Jurídica',
          'Unidad de Finanzas y Administración',
          'Unidad de Infraestructura Pública',
          'Unidad de Desarrollo Humano',
        ],
      },
      {
        nombre: 'Subalcaldía Distrito Municipal 6',
        unidades: [
          'Asesoría Jurídica',
          'Unidad de Finanzas y Administración',
          'Unidad de Infraestructura Pública',
          'Unidad de Desarrollo Humano',
        ],
      },
      {
        nombre: 'Subalcaldía Distrito Municipal 7',
        unidades: [
          'Asesoría Jurídica',
          'Unidad de Finanzas y Administración',
          'Unidad de Infraestructura Pública',
          'Unidad de Desarrollo Humano',
        ],
      },
      {
        nombre: 'Subalcaldía Distrito Municipal 8',
        unidades: [
          'Asesoría Jurídica',
          'Unidad de Finanzas y Administración',
          'Unidad de Infraestructura Pública',
          'Unidad de Desarrollo Humano',
        ],
      },
      {
        nombre: 'Subalcaldía Distrito Municipal 9',
        unidades: [
          'Asesoría Jurídica',
          'Unidad de Finanzas y Administración',
          'Unidad de Infraestructura Pública',
          'Unidad de Desarrollo Humano',
        ],
      },
      {
        nombre: 'Subalcaldía Distrito Municipal 10',
        unidades: [
          'Asesoría Jurídica',
          'Unidad de Finanzas y Administración',
          'Unidad de Infraestructura Pública',
          'Unidad de Desarrollo Humano',
        ],
      },
      {
        nombre: 'Subalcaldía Distrito Municipal 11',
        unidades: [
          'Asesoría Jurídica',
          'Unidad de Finanzas y Administración',
          'Unidad de Infraestructura Pública',
          'Unidad de Desarrollo Humano',
        ],
      },
      {
        nombre: 'Subalcaldía Distrito Municipal 12',
        unidades: [
          'Asesoría Jurídica',
          'Unidad de Finanzas y Administración',
          'Unidad de Infraestructura Pública',
          'Unidad de Desarrollo Humano',
        ],
      },
      {
        nombre: 'Subalcaldía Distrito Municipal 13',
        unidades: [
          'Asesoría Jurídica',
          'Unidad de Finanzas y Administración',
          'Unidad de Infraestructura Pública',
          'Unidad de Desarrollo Humano',
        ],
      },
      {
        nombre: 'Subalcaldía Distrito Municipal 14',
        unidades: [
          'Asesoría Jurídica',
          'Unidad de Finanzas y Administración',
          'Unidad de Infraestructura Pública',
          'Unidad de Desarrollo Humano',
        ],
      },
    ],
  },
];

export const LISTA_SECRETARIAS: string[] = ESTRUCTURA_ORGANICA_GAMEA.map((s) => s.nombre);

// Diccionario plano retrocompatible: Dirección -> Unidades
export const ORGANIGRAMA_GAMEA: Record<string, string[]> = {};
for (const sec of ESTRUCTURA_ORGANICA_GAMEA) {
  for (const dir of sec.direcciones) {
    ORGANIGRAMA_GAMEA[dir.nombre] = dir.unidades;
  }
}

export const LISTA_DIRECCIONES = Object.keys(ORGANIGRAMA_GAMEA).sort((a, b) =>
  a.localeCompare(b, 'es', { numeric: true })
);

// Helpers de resolución jerárquica
export function getDireccionesBySecretaria(secretaria: string): string[] {
  if (!secretaria || secretaria === 'ALL') {
    return LISTA_DIRECCIONES;
  }
  const sec = ESTRUCTURA_ORGANICA_GAMEA.find(
    (s) =>
      s.nombre.toLowerCase() === secretaria.toLowerCase() ||
      (s.nombre.toLowerCase().includes('subalcal') && secretaria.toLowerCase().includes('subalcal'))
  );
  if (!sec) return [];
  return sec.direcciones
    .map((d) => d.nombre)
    .sort((a, b) => a.localeCompare(b, 'es', { numeric: true }));
}

export function getUnidadesByDireccion(secretaria: string, direccion: string): string[] {
  if (!direccion || direccion === 'ALL') {
    if (!secretaria || secretaria === 'ALL') return [];
    // Si hay secretaría pero no dirección, retornar todas las unidades de esa secretaría
    const sec = ESTRUCTURA_ORGANICA_GAMEA.find(
      (s) =>
        s.nombre.toLowerCase() === secretaria.toLowerCase() ||
        (s.nombre.toLowerCase().includes('subalcal') && secretaria.toLowerCase().includes('subalcal'))
    );
    if (!sec) return [];
    const allUnits = sec.direcciones.flatMap((d) => d.unidades);
    return Array.from(new Set(allUnits)).sort((a, b) => a.localeCompare(b, 'es', { numeric: true }));
  }

  // Buscar unidades de la dirección específica
  for (const sec of ESTRUCTURA_ORGANICA_GAMEA) {
    const dir = sec.direcciones.find(
      (d) => d.nombre.toLowerCase() === direccion.toLowerCase()
    );
    if (dir) {
      return [...dir.unidades].sort((a, b) => a.localeCompare(b, 'es', { numeric: true }));
    }
  }

  // Fallback al diccionario plano
  return (ORGANIGRAMA_GAMEA[direccion] || []).slice().sort((a, b) => a.localeCompare(b, 'es', { numeric: true }));
}

export function findSecretariaForDireccion(direccion: string): string | null {
  if (!direccion || direccion === 'ALL') return null;
  const dirNorm = direccion.trim().toLowerCase();
  for (const sec of ESTRUCTURA_ORGANICA_GAMEA) {
    if (sec.nombre.toLowerCase() === dirNorm) return sec.nombre;
    for (const d of sec.direcciones) {
      if (d.nombre.toLowerCase() === dirNorm) return sec.nombre;
    }
  }
  if (dirNorm.includes('subalcald') || dirNorm.includes('sub alcald') || dirNorm.startsWith('distrito')) {
    return 'Subalcaldías';
  }
  return null;
}

export function findDireccionForUnidad(unidad: string): string | null {
  if (!unidad || unidad === 'ALL') return null;
  const uNorm = unidad.trim().toLowerCase();
  for (const sec of ESTRUCTURA_ORGANICA_GAMEA) {
    for (const d of sec.direcciones) {
      if (d.unidades.some((u) => u.toLowerCase() === uNorm)) {
        return d.nombre;
      }
    }
  }
  return null;
}

export function findSecretariaForUnidad(unidad: string): string | null {
  if (!unidad || unidad === 'ALL') return null;
  const uNorm = unidad.trim().toLowerCase();
  for (const sec of ESTRUCTURA_ORGANICA_GAMEA) {
    for (const d of sec.direcciones) {
      if (d.unidades.some((u) => u.toLowerCase() === uNorm)) {
        return sec.nombre;
      }
    }
  }
  return null;
}

// ---------------------------------------------------------------------------
// Ubicación oficial de un funcionario. Mismo criterio que official_placement en
// backend/modules/shared/organigrama.py: ignora acentos, mayúsculas y el prefijo "Unidad de".
// ---------------------------------------------------------------------------
export interface UbicacionOrganica {
  secretaria: string;
  direccion: string;
  unidad: string;
}

/** Clave de comparación: sin acentos, mayúsculas, puntuación ni espacios repetidos. */
export function claveNombre(nombre?: string | null): string {
  return (nombre || '')
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim();
}

/** Clave de una unidad sin el prefijo: "Unidad De Prensa" y "Prensa" coinciden. */
export function claveUnidad(nombre?: string | null): string {
  const clave = claveNombre(nombre).replace(/^unidad (?:(?:de la|de los|de las|del|de) )?/, '');
  return clave === 'imagen corporativo' ? 'imagen corporativa' : clave;
}

const CLAVES_VACIAS = new Set([
  '', 'none', 'nan', 'no asignada', 'no especificada', 'sin unidad asignada', 'otras direcciones',
]);

const ALIAS_DIRECCIONES: Record<string, string> = {
  dicom: 'Dirección de Comunicación',
  dircom: 'Dirección de Comunicación',
  dcom: 'Dirección de Comunicación',
  rrhh: 'Dirección de Talento Humano',
  dth: 'Dirección de Talento Humano',
};

const SECRETARIA_POR_CLAVE = new Map(LISTA_SECRETARIAS.map((s) => [claveNombre(s), s]));
const DIRECCION_POR_CLAVE = new Map<string, UbicacionOrganica>();
const UNIDADES_POR_CLAVE = new Map<string, UbicacionOrganica[]>();
for (const sec of ESTRUCTURA_ORGANICA_GAMEA) {
  for (const dir of sec.direcciones) {
    DIRECCION_POR_CLAVE.set(claveNombre(dir.nombre), { secretaria: sec.nombre, direccion: dir.nombre, unidad: '' });
    for (const unidad of dir.unidades) {
      const clave = claveUnidad(unidad);
      const ubicaciones = UNIDADES_POR_CLAVE.get(clave) || [];
      ubicaciones.push({ secretaria: sec.nombre, direccion: dir.nombre, unidad });
      UNIDADES_POR_CLAVE.set(clave, ubicaciones);
    }
  }
}

function buscarUnidad(nombre: string, direccion?: string | null): UbicacionOrganica | null {
  const opciones = UNIDADES_POR_CLAVE.get(claveUnidad(nombre)) || [];
  const propia = opciones.find((o) => o.direccion === direccion);
  if (propia) return propia;
  // Un nombre repetido (unidades de las subalcaldías) no permite deducir la dirección
  if (opciones.length !== 1) return null;
  const direccionConocida = !!direccion && DIRECCION_POR_CLAVE.has(claveNombre(direccion));
  if (direccionConocida && claveNombre(nombre) !== claveNombre(opciones[0].unidad)) return null;
  return opciones[0];
}

/** Nombre oficial de una dirección, subalcaldía o secretaría; null si no figura en el organigrama. */
export function direccionOficial(nombre?: string | null): string | null {
  const clave = claveNombre(nombre);
  if (CLAVES_VACIAS.has(clave)) return null;
  const directa = DIRECCION_POR_CLAVE.get(clave)?.direccion || SECRETARIA_POR_CLAVE.get(clave) || ALIAS_DIRECCIONES[clave];
  if (directa) return directa;
  if (/sub ?alcald|distrito/.test(clave)) {
    const numero = Number(clave.match(/\b(?:d ?)?0?(\d{1,2})\b/)?.[1]);
    if (numero >= 1 && numero <= 14) return `Subalcaldía Distrito Municipal ${numero}`;
    return clave.includes('alcald') ? 'Subalcaldías' : null;
  }
  if (clave.startsWith('unidad ')) return null;
  if (clave.includes('comunicaci') && !buscarUnidad(nombre || '')) return 'Dirección de Comunicación';
  if (clave.includes('talento humano') || clave.includes('recursos humanos')) return 'Dirección de Talento Humano';
  if (clave.includes('asesor') && clave.includes('legal') && !buscarUnidad(nombre || '')) {
    return 'Dirección General de Asesoría Legal';
  }
  if (clave === 'direccion planificacion') return 'Dirección de Planificación';
  for (const prefijo of ['direccion de ', 'direccion del ', 'direccion ']) {
    const encontrada = DIRECCION_POR_CLAVE.get(prefijo + clave);
    if (encontrada) return encontrada.direccion;
  }
  return null;
}

function secretariaDe(direccion?: string | null): string {
  const clave = claveNombre(direccion);
  return DIRECCION_POR_CLAVE.get(clave)?.secretaria || SECRETARIA_POR_CLAVE.get(clave) || '';
}

/** Lugar que ocupa un funcionario en el organigrama. Lo que no figura en él se devuelve como se escribió. */
export function ubicacionOficial(direccion?: string | null, unidad?: string | null): UbicacionOrganica {
  const dirEscrita = (direccion || '').trim();
  const uniEscrita = CLAVES_VACIAS.has(claveNombre(unidad)) ? '' : (unidad || '').trim();
  const en = (d: string, u: string): UbicacionOrganica => ({ secretaria: secretariaDe(d), direccion: d, unidad: u });

  let dir = direccionOficial(dirEscrita);
  if (uniEscrita) {
    const hallada = buscarUnidad(uniEscrita, dir);
    if (hallada) return hallada;
    const clave = claveNombre(uniEscrita);
    const comoDireccion = direccionOficial(uniEscrita);
    if (clave.startsWith('direccion ') && dir && comoDireccion === dir) return en(dir, '');
    if (DIRECCION_POR_CLAVE.has(clave) || SECRETARIA_POR_CLAVE.has(clave)) {
      if (!dir || comoDireccion === dir || secretariaDe(comoDireccion) === dir) {
        return en(comoDireccion || dirEscrita, '');
      }
    }
  }
  if (!dir && dirEscrita) {
    const hallada = buscarUnidad(dirEscrita); // el dato de "dirección" es en realidad una unidad
    if (hallada && (!uniEscrita || claveNombre(uniEscrita) === claveNombre(dirEscrita))) return hallada;
  }
  if (!dir && !dirEscrita && uniEscrita) dir = direccionOficial(uniEscrita);
  return en(dir || dirEscrita, uniEscrita);
}
