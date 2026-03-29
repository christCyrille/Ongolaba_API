#! /bin/bash


git add .

git commit -m "DELETTE"

if [ -z "144.91.122.214" ]
then
    echo "DIGITAL_OCEAN_IP_ADDRESS not defined"
    exit 0
fi

git archive --format tar --output ./project_evenmt.tar master

echo "Uploading the project.....:-)...Be Patient!"
scp ./project_evenmt.tar root@144.91.122.214:/tmp/project_evenmt.tar
echo "Upload complete....:-)"


echo "Building the image......."
ssh -tt -o StrictHostKeyChecking=no root@144.91.122.214 << 'ENDSSH'

    mkdir -p /app_evenmt
    rm -rf /app_evenmt/* && tar -xf /tmp/project_evenmt.tar -C /app_evenmt
    docker-compose -f /app_evenmt/production.yml up --build -d --remove-orphans

ENDSSH
echo "Build completed successfully.......:-)"