// Drops that creep over a fountain bowl's lip, down its side and off its foot into the pool, one
// at a time from each of DRIPS places round it. dribble.gdshader draws them and pool.gdshader
// the ring each makes, so both take the time from here. rustboro_fountain.py lays the drops'
// path out in seconds and ends it at LANDS.
const float DRIPS = 13.0;
const float LANDS = 1.75;

float drip_seed(float place) {
	return fract(sin(place * 12.9898 + 4.1) * 43758.5453);
}

// Where in its share of the circle a place's drops run, from the middle of it.
float drip_offset(float place) {
	return 0.22 * (drip_seed(place + 31.0) - 0.5);
}

// Seconds since the place's latest drop set off.
float drip_age(float place, float time) {
	float every = 2.2 + 1.6 * drip_seed(place + 57.0);
	return mod(time + every * drip_seed(place), every);
}
