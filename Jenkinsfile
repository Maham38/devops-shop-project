pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
        buildDiscarder(logRotator(numToKeepStr: '10'))
    }

    // Fires when GitHub sends a push webhook to http://<jenkins>:8080/github-webhook/
    triggers { githubPush() }

    parameters {
        string(name: 'CLEANUP_DELAY_MINUTES', defaultValue: '10',
               description: 'Minutes to wait (for verification and screenshots) before cleanup starts')
        booleanParam(name: 'RUN_CLEANUP', defaultValue: true,
                     description: 'Run the cleanup stage at the end of the pipeline')
    }

    environment {
                credentialsId: 'dockerhub-credentials',
               DOCKERHUB_USER  = 'maham2238'      // <-- CHANGE THIS
        IMAGE_TAG       = "${BUILD_NUMBER}"
        COMPOSE_PROJECT = "shop-${BUILD_NUMBER}"
    }

    stages {

        // ---------------------------------------------------------------- 1
        stage('1. Code Fetch') {
            steps {
                checkout scm
                sh '''
                    echo "Repository : $(git config --get remote.origin.url)"
                    echo "Branch     : ${GIT_BRANCH:-$(git rev-parse --abbrev-ref HEAD)}"
                    echo "Commit     : $(git rev-parse --short HEAD)"
                    echo "Author     : $(git log -1 --pretty=%an)"
                    echo "Message    : $(git log -1 --pretty=%s)"
                    git status -sb
                    echo "Checkout status: SUCCESS"
                '''
            }
        }

        // ---------------------------------------------------------------- 2
        stage('2. Code Build') {
            agent {
                docker {
                    image 'python:3.11-slim'
                    args  '-e HOME=/tmp -e PIP_CACHE_DIR=/tmp/pip-cache'
                    reuseNode true
                }
            }
            steps {
                // any non-zero exit code fails the stage, so later stages never run
                sh '''
                    set -e
                    python -m venv /tmp/venv
                    for svc in product-service order-service frontend; do
                        echo "=== Building $svc ==="
                        /tmp/venv/bin/pip install -q -r services/$svc/requirements.txt
                        python -m compileall -q services/$svc
                        echo "$svc: build OK"
                    done
                '''
            }
        }

        // ---------------------------------------------------------------- 3
        stage('3. Unit Tests') {
            agent {
                docker {
                    image 'python:3.11-slim'
                    args  '-e HOME=/tmp -e PIP_CACHE_DIR=/tmp/pip-cache'
                    reuseNode true
                }
            }
            steps {
                sh '''
                    rm -rf reports && mkdir -p reports
                    python -m venv /tmp/venv
                    rc=0
                    for svc in product-service order-service frontend; do
                        echo "=== Unit tests: $svc ==="
                        /tmp/venv/bin/pip install -q -r services/$svc/requirements-test.txt
                        (cd services/$svc && /tmp/venv/bin/python -m pytest -q -p no:cacheprovider \
                            --junitxml=../../reports/unit-$svc.xml) || rc=1
                    done
                    exit $rc
                '''
            }
            post {
                always { junit allowEmptyResults: true, testResults: 'reports/unit-*.xml' }
            }
        }

        // ---------------------------------------------------------------- 4
        stage('4. Docker Images') {
            steps {
                sh '''
                    set -e
                    docker build -t $DOCKERHUB_USER/shop-product:$IMAGE_TAG  -t $DOCKERHUB_USER/shop-product:latest  services/product-service
                    docker build -t $DOCKERHUB_USER/shop-order:$IMAGE_TAG    -t $DOCKERHUB_USER/shop-order:latest    services/order-service
                    docker build -t $DOCKERHUB_USER/shop-frontend:$IMAGE_TAG -t $DOCKERHUB_USER/shop-frontend:latest \
                                 --build-arg APP_VERSION=$IMAGE_TAG services/frontend
                '''
                withCredentials([usernamePassword(credentialsId: 'dockerhub-creds',
                                                  usernameVariable: 'DH_USER',
                                                  passwordVariable: 'DH_PASS')]) {
                    sh '''
                        set -e
                        echo "$DH_PASS" | docker login -u "$DH_USER" --password-stdin
                        for img in product order frontend; do
                            docker push $DOCKERHUB_USER/shop-$img:$IMAGE_TAG
                            docker push $DOCKERHUB_USER/shop-$img:latest
                        done
                        docker logout
                    '''
                }
            }
        }

        // ---------------------------------------------------------------- 5
        stage('5. Functional Tests (Selenium)') {
            steps {
                sh '''
                    set -e
                    rm -rf tests/reports && mkdir -p tests/reports
                    export PRODUCT_IMAGE=$DOCKERHUB_USER/shop-product:$IMAGE_TAG
                    export ORDER_IMAGE=$DOCKERHUB_USER/shop-order:$IMAGE_TAG
                    export FRONTEND_IMAGE=$DOCKERHUB_USER/shop-frontend:$IMAGE_TAG

                    docker compose -p $COMPOSE_PROJECT up -d

                    docker run --rm \
                        --network ${COMPOSE_PROJECT}_default \
                        -u $(id -u):$(id -g) -e HOME=/tmp \
                        -e BASE_URL=http://frontend:5000 \
                        -e SELENIUM_URL=http://selenium:4444/wd/hub \
                        -v "$WORKSPACE/tests:/tests" -w /tests \
                        python:3.11-slim \
                        sh -c "pip install -q --user -r requirements.txt && python -m pytest -v -p no:cacheprovider --junitxml=reports/functional.xml"
                '''
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'tests/reports/functional.xml'
                    archiveArtifacts artifacts: 'tests/reports/**', allowEmptyArchive: true
                    sh 'docker compose -p $COMPOSE_PROJECT down -v || true'
                }
            }
        }

        // ---------------------------------------------------------------- 6
        stage('6. Kubernetes Deployment') {
            steps {
                sh '''
                    set -e
                    minikube status >/dev/null 2>&1 || minikube start --driver=docker --cpus=3 --memory=6144
                    minikube addons enable metrics-server

                    # put the real image names/tags into the manifests
                    rm -rf build && mkdir -p build && cp -r k8s build/k8s
                    sed -i "s|__DOCKERHUB_USER__|$DOCKERHUB_USER|g; s|__IMAGE_TAG__|$IMAGE_TAG|g" build/k8s/*.yaml

                    kubectl apply -f build/k8s/
                    kubectl -n shop rollout status deployment/postgres        --timeout=240s
                    kubectl -n shop rollout status deployment/product-service --timeout=300s
                    kubectl -n shop rollout status deployment/order-service   --timeout=300s
                    kubectl -n shop rollout status deployment/frontend        --timeout=300s
                    kubectl -n shop get pods,svc,pvc,hpa -o wide

                    # verify the application is reachable from outside the cluster
                    URL="http://$(minikube ip):30080"
                    curl -sf --retry 10 --retry-delay 3 --retry-connrefused $URL/health
                    echo
                    curl -sf $URL/ | grep -q "Mini Shop" && echo "Application is accessible and operational"
                '''
            }
        }

        // ---------------------------------------------------------------- 7
        stage('7. Prometheus & Grafana') {
            steps {
                sh '''
                    set -e
                    helm repo add prometheus-community https://prometheus-community.github.io/helm-charts || true
                    helm repo update
                    helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
                        --namespace monitoring --create-namespace \
                        -f monitoring/values.yaml --wait --timeout 10m
                    kubectl apply -f monitoring/servicemonitor.yaml
                    kubectl apply -f monitoring/dashboard-configmap.yaml
                    kubectl -n monitoring get pods
                    echo "Grafana    : http://$(minikube ip):32000  (admin / admin123)"
                    echo "Prometheus : http://$(minikube ip):32090"
                '''
            }
        }

        // ---------------------------------------------------------------- 8
        stage('8. Cleanup') {
            when { expression { return params.RUN_CLEANUP } }
            steps {
                echo "Waiting ${params.CLEANUP_DELAY_MINUTES} minute(s) so the deployment and monitoring can be verified..."
                sleep time: params.CLEANUP_DELAY_MINUTES.toInteger(), unit: 'MINUTES'
                sh '''
                    # Docker: containers, volumes and local images
                    docker compose -p $COMPOSE_PROJECT down -v --remove-orphans || true
                    for img in product order frontend; do
                        docker rmi -f $DOCKERHUB_USER/shop-$img:$IMAGE_TAG $DOCKERHUB_USER/shop-$img:latest || true
                    done
                    docker image prune -f || true

                    # Kubernetes: monitoring first, then the application (Deployments, Services, HPA, PVC, PV)
                    kubectl delete -f monitoring/dashboard-configmap.yaml --ignore-not-found
                    kubectl delete -f monitoring/servicemonitor.yaml --ignore-not-found
                    helm uninstall monitoring -n monitoring || true
                    kubectl delete namespace monitoring --ignore-not-found
                    kubectl delete -f k8s/ --ignore-not-found
                    echo "Cleanup finished"
                '''
            }
        }
    }

    post {
        success { echo 'Pipeline finished successfully.' }
        failure { echo 'Pipeline failed - check the stage logs above.' }
    }
}
