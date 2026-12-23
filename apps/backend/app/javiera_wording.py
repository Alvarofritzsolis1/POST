"""Editable plain text. Placeholders bind to validated document fields."""

INSTRUMENT_TEXT = {
    "labor_contract": {
        "intro": "En {{extra.contract_city}}, el {{event.date}}, las partes individualizadas a continuación acuerdan este contrato de trabajo.",
        "employer_title": "Empleadora.",
        "employer": "{{employer.name}}, RUT {{employer.rut}}, representada por {{extra.representative_name}}, RUT {{extra.representative_rut}}, ambos con domicilio para estos efectos en {{extra.employer_address}}, {{extra.employer_commune}}{{extra.employer_email}}.",
        "worker_title": "Persona trabajadora.",
        "worker": "{{worker.name}}, RUT {{worker.rut}}, nacionalidad {{extra.worker_nationality}}, con fecha de nacimiento {{extra.worker_birthdate}}, con domicilio en {{extra.worker_address}}, {{extra.worker_commune}}{{extra.worker_email}}.",
        "service_title": "Primera. Servicios y lugar de trabajo",
        "service": "La persona trabajadora prestará servicios como {{role}} en {{site.name}}, {{extra.site_address}}, bajo la dependencia de la empleadora. Las funciones pactadas son las siguientes.\n{{contract.service}}",
        "hours_title": "Segunda. Jornada de trabajo",
        "hours": "La jornada ordinaria será de {{contract.hours}} horas semanales y se distribuirá de la siguiente manera.\n{{contract.schedule}}",
        "pay_title": "Tercera. Remuneración y pago",
        "pay": "La empleadora pagará un sueldo base de {{contract.salary}}. La periodicidad de pago será {{extra.payment_frequency}} y la forma de pago será {{contract.payment_method}}.",
        "plazo_fijo_title": "Cuarta. Inicio y duración",
        "plazo_fijo": "El contrato es a plazo fijo, desde el {{contract.start}} hasta el {{contract.end}}.",
        "attendance_title": "Quinta. Asistencia, descansos y horas extraordinarias",
        "attendance": "La persona trabajadora registrará su asistencia por el medio habilitado por la empleadora. Los descansos se otorgarán conforme a la ley y a la jornada pactada. Las horas extraordinarias se ajustarán a las causales, límites, formalidades y recargos legales.",
        "safety_title": "Sexta. Seguridad y salud en el trabajo",
        "safety": "La empleadora informará los riesgos antes del inicio de las labores, impartirá la instrucción aplicable y proporcionará sin costo los elementos de protección adecuados al riesgo. La persona trabajadora seguirá los procedimientos del frente, cuidará el equipo e informará de inmediato las condiciones inseguras. Podrá interrumpir el trabajo ante un riesgo grave e inminente en los términos legales.",
        "rules_title": "Séptima. Reglamento y modificaciones",
        "rules": "La empleadora entregará el reglamento interno que corresponda. Las modificaciones pactadas se consignarán por escrito y serán suscritas por ambas partes.",
        "additional_title": "Octava. Otros pactos y beneficios",
        "additional": "{{contract.additional_terms}}",
        "indefinido_title": "Cuarta. Inicio y duración",
        "indefinido": "El contrato es de duración indefinida y las labores comienzan el {{contract.start}}.",
        "obra_faena_title": "Cuarta. Inicio y duración",
        "obra_faena": "El contrato comienza el {{contract.start}} y se celebra por la obra o faena individualizada a continuación. El término se determina por la conclusión del trabajo convenido.\n{{contract.work_scope_end}}",
        "copies": "Se firma en dos ejemplares de igual tenor. Cada parte conserva el suyo."
    },
    "transfer_addendum": {
        "intro": "Con fecha {{event.date}}, comparecen {{employer.name}}, RUT {{employer.rut}}, representada por {{extra.representative_name}}{{extra.representative_rut}}, y {{worker.name}}, RUT {{worker.rut}}. Las partes acuerdan modificar el contrato individualizado a continuación.",
        "original_title": "Contrato original.",
        "original": "{{contract.original_ref}}",
        "transfer_title": "Primera. Lugar de prestación.",
        "transfer": "A contar del {{contract.transfer_date}}, la persona trabajadora prestará servicios como {{role}} en {{site.name}}, {{extra.site_address}}. El lugar anterior era {{contract.origin}}.",
        "prevention_title": "Información preventiva.",
        "prevention": "Antes de iniciar labores en el nuevo frente, la empleadora informará los riesgos y medidas aplicables y coordinará las interferencias de la faena.",
        "terms_title": "Segunda. Estipulaciones vigentes.",
        "terms": "Las demás cláusulas del contrato se mantienen vigentes.",
        "copies": "Se firma en dos ejemplares de igual tenor. Cada parte conserva el suyo."
    },
    "extension_addendum": {
        "intro": "Con fecha {{event.date}}, comparecen {{employer.name}}, RUT {{employer.rut}}, representada por {{extra.representative_name}}{{extra.representative_rut}}, y {{worker.name}}, RUT {{worker.rut}}. Las partes acuerdan modificar el contrato individualizado a continuación.",
        "original_title": "Contrato original.",
        "original": "{{contract.original_ref}}",
        "extension_title": "Primera. Prórroga.",
        "extension": "El contrato a plazo fijo iniciado el {{contract.start}}, con vencimiento original el {{contract.end}}, se prorroga por primera vez hasta el {{contract.new_end}}.",
        "terms_title": "Segunda. Estipulaciones vigentes.",
        "terms": "Las demás cláusulas del contrato se mantienen vigentes.",
        "copies": "Se firma en dos ejemplares de igual tenor. Cada parte conserva el suyo."
    },
    "sworn_declaration": {
        "intro": "Con fecha {{event.date}}, yo, {{extra.representative_name}}{{extra.representative_rut}}, en representación de {{employer.name}}, RUT {{employer.rut}}, declaro bajo juramento que la empresa no tuvo personal prestando servicios en {{site.name}}, {{extra.site_address}} durante {{extra.declaration_period}}.",
        "recipient_title": "Destinataria.",
        "recipient": "{{extra.principal_company}}, RUT {{extra.principal_rut}}.",
        "reason_title": "Motivo consignado.",
        "reason": "{{contract.declaration_reason}}",
        "evidence_title": "Registros revisados.",
        "evidence": "{{event.declaration_evidence}}"
    }
}
