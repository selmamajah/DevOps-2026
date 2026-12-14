-- User aplikasi hanya boleh membaca data classicmodels.
REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'axon'@'%';
GRANT SELECT ON classicmodels.* TO 'axon'@'%';
FLUSH PRIVILEGES;
