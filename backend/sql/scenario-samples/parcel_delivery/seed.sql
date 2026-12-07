INSERT INTO hubs SELECT g,'Trạm '||g FROM generate_series(1,12) g;
INSERT INTO clients SELECT g,'Đơn vị '||g FROM generate_series(1,90) g;
INSERT INTO couriers SELECT g,'Nhân viên '||g FROM generate_series(1,30) g;
INSERT INTO shipments SELECT g,1+(g-1)%90,1+(g-1)%10,1+(g-1)%30,(20+(g%20)*5)::numeric(12,2),'in_transit' FROM generate_series(1,1800) g;
INSERT INTO tracking_events SELECT g,1+(g-1)%1800,CASE WHEN g<=1800 THEN 'received' ELSE 'dispatched' END FROM generate_series(1,3600) g;
