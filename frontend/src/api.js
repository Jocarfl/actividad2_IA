const API_BASE_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

async function request(path, options = {}) {
    const response = await fetch(`${API_BASE_URL}${path}`, {
        headers: {
            "Content-Type": "application/json",
            ...options.headers,
        },
        ...options,
    });

    const data = await response.json().catch(() => null);

    if (!response.ok) {
        if (Array.isArray(data?.detail)) {
            const firstMsg = data.detail[0]?.msg || "Los datos introducidos no son válidos.";
            throw new Error(firstMsg.replace(/^Value error,\s*/i, ""));
        }
        throw new Error(data?.detail || "No se pudo completar la petición.");
    }

    return data;
}

export function getServices() {
    return request("/api/services");
}

export function getWorkingHours() {
    return request("/api/working-hours");
}

export function getAvailability(date, serviceId) {
    const params = new URLSearchParams({
        date,
        service_id: String(serviceId),
    });
    return request(`/api/availability?${params.toString()}`);
}

export function createBooking(payload) {
    return request("/api/bookings", {
        method: "POST",
        body: JSON.stringify(payload),
    });
}

export function getBooking(bookingCode) {
    return request(`/api/bookings/${encodeURIComponent(bookingCode.trim().toUpperCase())}`);
}

export function cancelBooking(bookingCode) {
    return request(
        `/api/bookings/${encodeURIComponent(bookingCode.trim().toUpperCase())}/cancel`,
        { method: "PATCH" }
    );
}