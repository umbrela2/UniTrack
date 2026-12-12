FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY unitrack.html /usr/share/nginx/html/unitrack.html
COPY config.js /usr/share/nginx/html/config.js

EXPOSE 80
