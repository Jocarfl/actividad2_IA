import { useEffect, useState } from "react";
import { createBooking, getAvailability } from "../api";

function getTodayLocalISO() {
    const now = new Date();
    const year = now.getFullYear();
    const month = String(now.getMonth() + 1).padStart(2, "0");
    const day = String(now.getDate()).padStart(2, "0");
    return `${year}-${month}-${day}`;
}

export default function BookingForm({ services, initialServiceId }) {
    const today = getTodayLocalISO();

    const [serviceId, setServiceId] = useState(
        initialServiceId ? String(initialServiceId) : ""
    );
    const [date, setDate] = useState(today);
    const [availableSlots, setAvailableSlots] = useState([]);
    const [loadingSlots, setLoadingSlots] = useState(false);
    const [selectedTime, setSelectedTime] = useState("");

    const [customerName, setCustomerName] = useState("");
    const [customerPhone, setCustomerPhone] = useState("");
    const [notes, setNotes] = useState("");

    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useState("");
    const [confirmedBooking, setConfirmedBooking] = useState(null);
    const [copied, setCopied] = useState(false);

    // Sincroniza el servicio elegido desde el catálogo o selecciona el primero por defecto
    useEffect(() => {
        if (initialServiceId) {
            setServiceId(String(initialServiceId));
        } else if (!serviceId && services.length > 0) {
            setServiceId(String(services[0].id));
        }
    }, [initialServiceId, services]);

    // Carga las horas disponibles al cambiar de servicio o fecha
    useEffect(() => {
        if (!serviceId || !date) return;

        let cancelled = false;
        setLoadingSlots(true);
        setSelectedTime("");
        setError("");

        getAvailability(date, Number(serviceId))
            .then((res) => {
                if (!cancelled) {
                    setAvailableSlots(res.available_slots);
                }
            })
            .catch((err) => {
                if (!cancelled) {
                    setAvailableSlots([]);
                    setError(err.message);
                }
            })
            .finally(() => {
                if (!cancelled) setLoadingSlots(false);
            });

        return () => {
            cancelled = true;
        };
    }, [serviceId, date]);

    async function handleSubmit(e) {
        e.preventDefault();
        setError("");

        if (!selectedTime) {
            setError("Por favor, selecciona una hora disponible.");
            return;
        }

        setSubmitting(true);
        try {
            const booking = await createBooking({
                service_id: Number(serviceId),
                customer_name: customerName,
                customer_phone: customerPhone,
                date,
                start_time: selectedTime,
                notes: notes.trim() || null,
            });
            setConfirmedBooking(booking);
            setCopied(false);
        } catch (err) {
            setError(err.message);
        } finally {
            setSubmitting(false);
        }
    }

    function handleReset() {
        setConfirmedBooking(null);
        setSelectedTime("");
        setCustomerName("");
        setCustomerPhone("");
        setNotes("");
        setError("");
        setCopied(false);
    }

    async function handleCopyCode() {
        if (!confirmedBooking) return;
        try {
            await navigator.clipboard.writeText(confirmedBooking.booking_code);
            setCopied(true);
        } catch {
            setCopied(false);
        }
    }

    if (confirmedBooking) {
        return (
            <section className="card confirmation-card">
                <h2>Cita confirmada</h2>
                <p className="subtitle">
                    Guarda este código para consultar o cancelar tu reserva (hasta 24 horas antes).
                </p>

                <div className="code-box">
                    <span className="booking-code">{confirmedBooking.booking_code}</span>
                    <button type="button" className="btn-secondary" onClick={handleCopyCode}>
                        {copied ? "Copiado" : "Copiar código"}
                    </button>
                </div>

                <dl className="details-grid">
                    <dt>Servicio</dt>
                    <dd>
                        {confirmedBooking.service_name} ({confirmedBooking.service_price} € ·{" "}
                        {confirmedBooking.service_duration_minutes} min)
                    </dd>
                    <dt>Fecha</dt>
                    <dd>{confirmedBooking.date}</dd>
                    <dt>Horario</dt>
                    <dd>
                        {confirmedBooking.start_time} - {confirmedBooking.end_time}
                    </dd>
                    <dt>Cliente</dt>
                    <dd>{confirmedBooking.customer_name}</dd>
                    <dt>Teléfono</dt>
                    <dd>{confirmedBooking.customer_phone}</dd>
                    {confirmedBooking.notes && (
                        <>
                            <dt>Notas</dt>
                            <dd>{confirmedBooking.notes}</dd>
                        </>
                    )}
                </dl>

                <button type="button" className="btn-primary" onClick={handleReset}>
                    Reservar otra cita
                </button>
            </section>
        );
    }

    return (
        <section className="card">
            <h2>Reservar cita</h2>
            <p className="subtitle">
                Selecciona servicio, día y hora libre para confirmar tu reserva al instante.
            </p>

            <form onSubmit={handleSubmit} className="form">
                <div className="form-row">
                    <label className="field">
                        <span>Servicio</span>
                        <select
                            value={serviceId}
                            onChange={(e) => setServiceId(e.target.value)}
                            required
                        >
                            {services.map((s) => (
                                <option key={s.id} value={s.id}>
                                    {s.name} — {s.price} € ({s.duration_minutes} min)
                                </option>
                            ))}
                        </select>
                    </label>

                    <label className="field">
                        <span>Fecha</span>
                        <input
                            type="date"
                            min={today}
                            value={date}
                            onChange={(e) => setDate(e.target.value)}
                            required
                        />
                    </label>
                </div>

                <div className="field">
                    <span>Horas disponibles</span>
                    {loadingSlots ? (
                        <p className="muted">Buscando huecos disponibles...</p>
                    ) : availableSlots.length === 0 ? (
                        <p className="muted">
                            No hay horas disponibles para este día (cerrado o sin huecos libres).
                        </p>
                    ) : (
                        <div className="slots-grid">
                            {availableSlots.map((slot) => (
                                <button
                                    key={slot}
                                    type="button"
                                    className={`slot-btn ${selectedTime === slot ? "slot-selected" : ""}`}
                                    onClick={() => setSelectedTime(slot)}
                                >
                                    {slot}
                                </button>
                            ))}
                        </div>
                    )}
                </div>

                <div className="form-row">
                    <label className="field">
                        <span>Nombre completo</span>
                        <input
                            type="text"
                            placeholder="Ej: María López"
                            value={customerName}
                            onChange={(e) => setCustomerName(e.target.value)}
                            maxLength={100}
                            required
                        />
                    </label>

                    <label className="field">
                        <span>Teléfono (solo números)</span>
                        <input
                            type="tel"
                            inputMode="numeric"
                            placeholder="Ej: 612345678"
                            value={customerPhone}
                            onChange={(e) => setCustomerPhone(e.target.value)}
                            maxLength={20}
                            required
                        />
                    </label>
                </div>

                <label className="field">
                    <span>Notas (opcional)</span>
                    <textarea
                        rows={2}
                        placeholder="Alguna preferencia o comentario..."
                        value={notes}
                        onChange={(e) => setNotes(e.target.value)}
                        maxLength={300}
                    />
                </label>

                {error && <p className="alert alert-error">{error}</p>}

                <button
                    type="submit"
                    className="btn-primary btn-full"
                    disabled={submitting || !selectedTime}
                >
                    {submitting ? "Confirmando reserva..." : "Confirmar reserva"}
                </button>
            </form>
        </section>
    );
}