export default function ServiceCatalog({ services, onSelectService }) {
    return (
        <section className="card">
            <h2>Nuestros servicios</h2>
            <p className="subtitle">Elige el servicio que necesitas y reserva tu cita online.</p>

            <div className="services-grid">
                {services.map((service) => (
                    <article key={service.id} className="service-item">
                        <div className="service-header">
                            <h3>{service.name}</h3>
                            <span className="price">{service.price.toFixed(2).replace(".00", "")} €</span>
                        </div>
                        <p className="service-desc">{service.description}</p>
                        <div className="service-footer">
                            <span className="duration">{service.duration_minutes} min</span>
                            <button
                                type="button"
                                className="btn-primary"
                                onClick={() => onSelectService(service.id)}
                            >
                                Reservar
                            </button>
                        </div>
                    </article>
                ))}
            </div>
        </section>
    );
}