const API_BASE = 'http://127.0.0.1:8000';

function getTrips(queryString = '') {
  return fetch(`${API_BASE}/trips${queryString}`)
    .then(response => response.json().then(data => ({ response, data })));
}

function loginPassenger(credentials) {
  return fetch(`${API_BASE}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(credentials)
  }).then(response => response.json().then(data => ({ response, data })));
}

function createBooking(tripId, token) {
  return fetch(`${API_BASE}/bookings`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`
    },
    body: JSON.stringify({ trip_id: Number(tripId), seats: 1 })
  }).then(response => response.json().then(data => ({ response, data })));
}
