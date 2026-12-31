"""Referencias técnicas editables para preparar el PTS de cada cargo de Javiera."""

from functools import lru_cache
import json
from pathlib import Path

from .javiera_studio import Block, SECTIONS, studio_role

REVISION = "PTS-CARGO-03"
SOURCE = Path(__file__).with_name("templates") / "javiera_pts_por_cargo.json"
BASIS = (
    "DS 44, arts. 7, 9, 10, 13, 15, 18, 19 y 20. Matriz, controles, máquinas, EPP, información, "
    "detención y coordinación de faenas.\n"
    "DS 594, MINSAL. Condiciones sanitarias y ambientales y exposición ocupacional.\n"
    "DS 76, arts. 5 y 6, cuando corresponda. Antecedentes y coordinación en régimen de subcontratación.\n"
    "Ley 16.744, art. 76 y Compendio SUSESO, Libro IV, Título I, letra D. "
    "Actuación de la empleadora ante accidentes graves o fatales."
)


@lru_cache(maxsize=1)
def profiles():
    return json.loads(SOURCE.read_text(encoding="utf-8"))


def technical_profile(role):
    return profiles().get(studio_role(role))


def apply_profile(content, profile, *, custom=False):
    """Incorpora la pauta por oficio sin reemplazar apartados propios del cliente."""
    title_objective, title_personnel, title_sequence, title_controls, title_response = SECTIONS["pts"]
    steps = profile["stages"]
    section_texts = {
        title_objective: profile["scope"],
        title_personnel: (
            profile["prerequisites"] + "\n\n"
            "Empleador: proporciona medios seguros, capacitación y controles según la evaluación.\n"
            "Supervisor: coordina, verifica condiciones y autoriza inicio y reanudación.\n"
            "Trabajador: inspecciona equipos, ejecuta tareas autorizadas y comunica o detiene ante peligro.\n"
            "Prevención: asesora en riesgos, controles y revisión cuando corresponda."
        ),
        title_sequence: "Ejecutar las etapas en orden, conforme a los procedimientos complementarios y manuales aplicables.",
        title_controls: "Contrastar las etapas con la MIPER. Priorizar eliminación, controles de ingeniería y protección colectiva antes de recurrir al EPP.",
        title_response: (
            profile["stop"] + "\n\n"
            "Frente a un riesgo grave e inminente, interrumpir el trabajo, alejarse si procede y "
            "avisar a la supervisión. Seguir el plan de emergencia del frente y mantener aislada la zona "
            "hasta la evaluación de la persona responsable. Registrar la interrupción y la liberación antes de reanudar."
        ),
    }
    details = [
        Block(
            section=f"pts-etapa-{number}",
            title=f"{number}. {method}",
            text=f"Peligros y consecuencias: {hazards}\nMétodo seguro y controles: {controls}\nVerificación: {evidence}",
        )
        for number, (method, hazards, controls, evidence) in enumerate(steps, 1)
    ]
    resources = Block(section="pts-recursos", title="Equipos, protección colectiva y EPP", text=(
        profile["resources"] + "\n\nInspeccionar protecciones y equipos antes de usar; retirar defectuosos y registrar mantenimiento según fabricante. Seleccionar EPP según riesgo residual real."
    ))
    basis = Block(section="pts-base-tecnica", title="Referencias y control de cambios", text=(
        BASIS + ("\n" + profile["legal_basis"] if profile.get("legal_basis") else "")
        + "\n\nRevisar ante cambios de tarea, método, equipos, materiales, frente o interferencias. Informar a la cuadrilla y registrar la instrucción realizada."
    ))
    if custom:
        content.blocks.extend([
            Block(title="Alcance de referencia para este cargo", text=section_texts[title_objective]),
            Block(title="Requisitos del oficio", text=profile["prerequisites"]),
            resources,
            *details,
            Block(section="pts-respuesta-referencia", title="Detención de referencia para este cargo", text=profile["stop"]),
            basis,
        ])
        return
    for block in content.blocks:
        block.text = section_texts[block.section]
    sequence_index = next(i for i, block in enumerate(content.blocks) if block.section == title_sequence)
    content.blocks.insert(sequence_index, resources)
    response_index = next(i for i, block in enumerate(content.blocks) if block.section == title_response)
    content.blocks[response_index:response_index] = details
    content.blocks.append(basis)
