CREATE TABLE venues(venue_id integer PRIMARY KEY,venue_name text NOT NULL,capacity integer NOT NULL);
CREATE TABLE events(event_id integer PRIMARY KEY,venue_id integer REFERENCES venues,event_name text NOT NULL,event_date date NOT NULL);
CREATE TABLE tickets(ticket_id integer PRIMARY KEY,event_id integer REFERENCES events,buyer_name text NOT NULL,price numeric(12,2) NOT NULL CHECK(price>=0),status text NOT NULL);
