const searchForm = document.getElementById('search-form');
const loginForm = document.getElementById('login-form');
const tripList = document.getElementById('trip-list');
const message = document.getElementById('message');

function renderTrips(items) {
  tripList.replaceChildren();
  if (items.length === 0) {
    const empty = document.createElement('p');
    empty.className = 'empty';
    empty.textContent = 'No trips found';
    tripList.appendChild(empty);
    return;
  }

  items.forEach(trip => {
    const card = document.createElement('article');
    card.className = 'trip-card';

    const title = document.createElement('h3');
    title.textContent = `${trip.origin} to ${trip.destination}`;
    card.appendChild(title);

    const operator = document.createElement('p');
    operator.textContent = `${trip.operator} - ${trip.bus_type}`;
    card.appendChild(operator);

    const departure = document.createElement('p');
    departure.textContent = trip.departure_at;
    card.appendChild(departure);

    const fare = document.createElement('p');
    fare.className = 'trip-fare';
    fare.textContent = `INR ${trip.fare_inr}`;
    card.appendChild(fare);

    const seats = document.createElement('p');
    seats.textContent = `${trip.seats_left} seats left`;
    card.appendChild(seats);

    const book = document.createElement('button');
    book.type = 'button';
    book.className = 'button button-primary book-btn';
    book.dataset.tripId = trip.id;
    book.textContent = 'Book one seat';
    card.appendChild(book);

    tripList.appendChild(card);
  });
}

function loadTrips(showCount = true) {
  const params = new URLSearchParams();
  const origin = document.getElementById('origin').value.trim();
  const destination = document.getElementById('destination').value.trim();
  const maxFare = document.getElementById('max-fare').value.trim();
  if (origin) params.append('origin', origin);
  if (destination) params.append('destination', destination);
  if (maxFare) params.append('max_fare', maxFare);
  const queryString = params.toString() ? `?${params.toString()}` : '';

  return getTrips(queryString)
    .then(({ response, data }) => {
      if (!response.ok) {
        message.textContent = typeof data.detail === 'string' ? data.detail : 'Could not load trips.';
        return;
      }
      renderTrips(data.items);
      if (showCount) message.textContent = `${data.total} trips found`;
    })
    .catch(() => {
      message.textContent = 'Could not reach SeatDesk.';
    });
}

searchForm.addEventListener('submit', event => {
  event.preventDefault();
  const maxFare = document.getElementById('max-fare').value.trim();
  if (maxFare && (!/^\d+$/.test(maxFare) || Number(maxFare) <= 0)) {
    message.textContent = 'Max fare must be a positive whole number';
    return;
  }
  loadTrips(true);
});

loginForm.addEventListener('submit', event => {
  event.preventDefault();
  const email = document.getElementById('email').value.trim();
  const password = document.getElementById('password').value;
  loginPassenger({ email, password })
    .then(({ response, data }) => {
      if (response.ok) {
        localStorage.setItem('seatdesk_token', data.access_token);
        message.textContent = `Logged in as ${email}`;
      } else {
        localStorage.removeItem('seatdesk_token');
        message.textContent = typeof data.detail === 'string' ? data.detail : 'Sign in failed.';
      }
    })
    .catch(() => {
      message.textContent = 'Could not reach SeatDesk.';
    });
});

tripList.addEventListener('click', event => {
  const button = event.target.closest('.book-btn');
  if (!button || !tripList.contains(button)) return;

  const token = localStorage.getItem('seatdesk_token');
  if (!token) {
    message.textContent = 'Please log in first';
    return;
  }

  createBooking(button.dataset.tripId, token)
    .then(({ response, data }) => {
      if (response.status === 201) {
        const bookingMessage = `Seat held: booking #${data.id}, INR ${data.amount_inr}`;
        return loadTrips(false).then(() => {
          message.textContent = bookingMessage;
        });
      }
      message.textContent = typeof data.detail === 'string' ? data.detail : 'Booking failed.';
    })
    .catch(() => {
      message.textContent = 'Could not reach SeatDesk.';
    });
});

loadTrips(true);
