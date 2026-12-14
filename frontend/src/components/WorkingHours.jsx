const DAY_NAMES = [
    "Lunes",
    "Martes",
    "Miércoles",
    "Jueves",
    "Viernes",
    "Sábado",
    "Domingo",
];

function formatSchedule(day) {
    if (day.is_closed) return "Cerrado";

    const shifts = [];
    if (day.morning_open && day.morning_close) {
        shifts.push(`${day.morning_open} - ${day.morning_close}`);
    }
    if (day.afternoon_open && day.afternoon_close) {
        shifts.push(`${day.afternoon_open} - ${day.afternoon_close}`);
    }
    return shifts.length > 0 ? shifts.join("  |  ") : "Cerrado";
}

export default function WorkingHours({ workingHours }) {
    // Convierte domingo=0 (JS) a lunes=0 (Python/BD)
    const todayIndex = (new Date().getDay() + 6) % 7;

    return (
        <section className="card">
            <h2>Horario semanal</h2>
            <ul className="hours-list">
                {workingHours.map((day) => {
                    const isToday = day.day_of_week === todayIndex;
                    return (
                        <li
                            key={day.id}
                            className={`hours-row ${isToday ? "hours-today" : ""} ${day.is_closed ? "hours-closed" : ""
                                }`}
                        >
                            <span className="day-name">
                                {DAY_NAMES[day.day_of_week]}
                                {isToday && <span className="today-tag">Hoy</span>}
                            </span>
                            <span className="day-time">{formatSchedule(day)}</span>
                        </li>
                    );
                })}
            </ul>
        </section>
    );
}