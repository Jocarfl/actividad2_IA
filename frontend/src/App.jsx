import { useEffect, useState } from "react";
import { getServices, getWorkingHours } from "./api";
import BookingForm from "./components/BookingForm";
import BookingLookup from "./components/BookingLookup";
import ServiceCatalog from "./components/ServiceCatalog";
import WorkingHours from "./components/WorkingHours";

export default function App() {
    const [activeTab, setActiveTab] = useState("catalog");
    const [services, setServices] = useState([]);
    const [workingHours, setWorkingHours] = useState([]);
    const [selectedServiceId, setSelectedServiceId] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");

    useEffect(() => {
        Promise.all([getServices(), getWorkingHours()])
            .then(([servicesData, hoursData]) => {
                setServices(servicesData);
                setWorkingHours(hoursData);
            })
            .catch(() => {
                setError(
                    "No se pudo conectar con el servidor. Comprueba que el backend esté arrancado en http://127.0.0.1:8000."
                );
            })
            .finally(() => setLoading(false));
    }, []);

    function handleSelectService(id) {
        setSelectedServiceId(id);
        setActiveTab("book");
    }

    return (
        <div className="app-container">
            <header className="header">
                <h1>Peluquería · Cita Online</h1>
                <p>Consulta nuestros servicios, horario semanal y reserva sin llamadas.</p>

                <nav className="tabs" aria-label="Navegación principal">
                    <button
                        type="button"
                        className={`tab ${activeTab === "catalog" ? "tab-active" : ""}`}
                        onClick={() => setActiveTab("catalog")}
                    >
                        Servicios y horario
                    </button>
                    <button
                        type="button"
                        className={`tab ${activeTab === "book" ? "tab-active" : ""}`}
                        onClick={() => setActiveTab("book")}
                    >
                        Reservar cita
                    </button>
                    <button
                        type="button"
                        className={`tab ${activeTab === "lookup" ? "tab-active" : ""}`}
                        onClick={() => setActiveTab("lookup")}
                    >
                        Mi reserva
                    </button>
                </nav>
            </header>

            <main className="main">
                {loading && <p className="muted center">Cargando datos...</p>}
                {error && <p className="alert alert-error">{error}</p>}

                {!loading && !error && (
                    <>
                        {activeTab === "catalog" && (
                            <div className="stack">
                                <ServiceCatalog
                                    services={services}
                                    onSelectService={handleSelectService}
                                />
                                <WorkingHours workingHours={workingHours} />
                            </div>
                        )}

                        {activeTab === "book" && (
                            <BookingForm
                                services={services}
                                initialServiceId={selectedServiceId}
                            />
                        )}

                        {activeTab === "lookup" && <BookingLookup />}
                    </>
                )}
            </main>
        </div>
    );
}