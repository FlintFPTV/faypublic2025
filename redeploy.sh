docker-compose -f docker-compose.prod.yml build;
docker-compose -f docker-compose.prod.yml up -d;
docker-compose -f docker-compose.prod.yml exec django python manage.py check;
docker-compose -f docker-compose.prod.yml exec django python manage.py migrate;
docker-compose -f docker-compose.prod.yml exec django python manage.py collectstatic --noinput;
docker-compose -f docker-compose.prod.yml restart django;
docker-compose -f docker-compose.prod.yml restart nginx;
docker-compose -f docker-compose.prod.yml restart traefik;
