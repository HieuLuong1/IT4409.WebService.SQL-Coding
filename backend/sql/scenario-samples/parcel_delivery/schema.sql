CREATE TABLE hubs(hub_id integer PRIMARY KEY,hub_name text NOT NULL);
CREATE TABLE clients(client_id integer PRIMARY KEY,client_name text NOT NULL);
CREATE TABLE couriers(courier_id integer PRIMARY KEY,courier_name text NOT NULL);
CREATE TABLE shipments(shipment_id integer PRIMARY KEY,client_id integer REFERENCES clients,hub_id integer REFERENCES hubs,courier_id integer REFERENCES couriers,fee numeric(12,2) NOT NULL,status text NOT NULL);
CREATE TABLE tracking_events(tracking_id integer PRIMARY KEY,shipment_id integer REFERENCES shipments,event_name text NOT NULL);
