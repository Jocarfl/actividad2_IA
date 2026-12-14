import { useState } from "react";
import { cancelBooking, getBooking } from "../api";

export default function BookingLookup() {
    const [code, setCode] = useState("");
    const [booking, setBooking] = useState(null);
    const [loading, setLoading] = useState(false);
    const [cancelling, setCancelling] = useState(false);
    const [error, setError] = useState("");
    const [successMsg, setSuccessMsg] = useState("");

    async function handleSearch(e) {
        e.preventDefault();
        const cleaned = code.trim().toUpperCase();
        if (!cleaned) return;

        setLoading(true);
        setError("");
        setSuccessMsg("");
        setBooking(null);

        try {
            const data = await getBooking(cleaned);
            setBooking(data);
        } catch (err) {
            setError(err.message);
        } finally {
            setLoading(false);
        }
    }

    async function handleCancel() {
        if (!booking) return;
        const confirmed = window.confirm(
            `¿Seguro que quieres cancelar la cita ${booking.booking_code}?`
        );
        if (!confirmed) return;

        setCancelling(true);
        setError("");
        setSuccessMsg("");

        try {
            const updated = await cancelBooking(booking.booking_code);
            setBooking(updated);
            setSuccessMsg("Tu cita ha sido cancelada correctamente.");
        } catch (err) {
            setError(err.message);
        } finally {
            setCancelling(false);
        }
    }

    return (
        <section className="card">
            <h2>Consultar o cancelar cita</h2>
            <p className="subtitle">
                Introduce el código que recibiste al reservar (por ejemplo, <code>CITA-7K4M9P</code>).
            </p>

            <form onSubmit={handleSearch} className="lookup-form">
                <input
                    type="text"
                    placeholder="Código de reserva (CITA-XXXXXX)"
                    value={code}
                    onChange={(e) => setCode(e.target.value)}
                    required
                />
                <button type="submit" className="btn-primary" disabled={loading}>
                    {loading ? "Buscando..." : "Buscar"}
                </button>
            </form>

            {error && <p className="alert alert-error">{error}</p>}
            {successMsg && <p className="alert alert-success">{successMsg}</p>}

            {booking && (
                <div className="booking-result">
                    <div className="booking-result-header">
                        <span className="booking-code">{booking.booking_code}</span>
                        <span
                            className={`status-badge ${booking.status === "confirmado" ? "status-confirmed" : "status-cancelled"
                                }`}
                        >
                            {booking.status === "confirmado" ? "Confirmada" : "Cancelada"}
                        </span>
                    </div>

                    <dl className="details-grid">
                        <dt>Servicio</dt>
                        <dd>
                            {booking.service_name} ({booking.service_price} € ·{" "}
                            {booking.service_duration_minutes} min)
                        </dd>
                        <dt>Fecha</dt>
                        <dd>{booking.date}</dd>
                        <dt>Horario</dt>
                        <dd>
                            {booking.start_time} - {booking.end_time}
                        </dd>
                        <dt>Cliente</dt>
                        <dd>{booking.customer_name}</dd>
                        <dt>Teléfono</dt>
                        <dd>{booking.customer_phone}</dd>
                        {booking.notes && (
                            <>
                                <dt>Notas</dt>
                                <dd>{booking.notes}</dd>
                            </>
                        )}
                    </dl>

                    {booking.status === "confirmado" && (
                        <div className="cancel-box">
                            <p className="muted">
                                Puedes cancelar sin coste hasta 24 horas antes del inicio de la cita.
                            </p>
                            <button
                                type="button"
                                className="btn-danger"
                                onClick={handleCancel}
                                disabled={cancelling}
                            >
                                {cancelling ? "Cancelando..." : "Cancelar cita"}
                            </button>
                        </div>
                    )}
                </div>
            )}
        </section>
    );
}