INSERT INTO venues SELECT g,'Địa điểm '||g,1000+g*100 FROM generate_series(1,6) g;
INSERT INTO events SELECT g,1+(g-1)%5,'Sự kiện '||g,DATE '2026-12-01'+g FROM generate_series(1,24) g;
INSERT INTO tickets SELECT g,1+(g-1)%24,'Khách '||g,(100+(g%9)*25)::numeric(12,2),CASE WHEN g%2=0 THEN 'paid' ELSE 'reserved' END FROM generate_series(1,1200) g;
